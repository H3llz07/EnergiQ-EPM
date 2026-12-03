"""App notification campaign builder, optimal 24h send scheduling, and payback analytics."""

import csv
import io
import math
from collections import Counter
from collections.abc import Sequence
from typing import Any

import polars as pl

from energiq.contracts import sanitize_csv_text

_DEFAULT_PEAK_HOURS: tuple[int, ...] = (18, 19, 20, 21)

_PRIORITY_RANK: dict[str, int] = {
    "critica_creg": 0,
    "alta_mora": 1,
    "optimizacion_24h": 2,
}


def compute_payback_months(
    estimated_cost_cop: int | float | None,
    saving_cop_month: float | None,
) -> int | None:
    """Return payback period in months (0 for zero-cost actions, None when non-positive saving)."""
    cost = float(estimated_cost_cop or 0.0)
    if cost <= 0.0:
        return 0
    saving = float(saving_cop_month or 0.0)
    if saving <= 0.0:
        return None
    return int(math.ceil(cost / saving))


def compute_optimal_send_hour(
    personal_peak_hour: int | float | None,
    peak_hours: Sequence[int] = _DEFAULT_PEAK_HOURS,
) -> int:
    """Schedule push notifications 1 hour before the household's personal 24h peak."""
    if personal_peak_hour is not None and not isinstance(personal_peak_hour, bool):
        try:
            peak_int = int(personal_peak_hour)
            if 0 <= peak_int <= 23:
                return (peak_int - 1) % 24
        except (TypeError, ValueError):
            pass
    anchor = min(peak_hours) if peak_hours else 18
    return (int(anchor) - 1) % 24


def format_send_window_label(send_hour: int, personal_peak_hour: int | None) -> str:
    """Build a concise Spanish label explaining the scheduled push window."""
    hour_str = f"{send_hour:02d}:00"
    if personal_peak_hour is not None and 0 <= personal_peak_hour <= 23:
        return f"{hour_str} (1h antes de pico {personal_peak_hour:02d}:00)"
    return f"{hour_str} (previo a punta SIN)"


def build_household_financial_index(recs_df: pl.DataFrame) -> dict[str, dict[str, Any]]:
    """Pre-aggregate top offer, payback months, and $0 quick-win metrics per household."""
    if recs_df.is_empty() or "household_id" not in recs_df.columns:
        return {}

    ordered = recs_df.sort("rank") if "rank" in recs_df.columns else recs_df
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in ordered.iter_rows(named=True):
        hid = str(row["household_id"])
        grouped.setdefault(hid, []).append(row)

    index: dict[str, dict[str, Any]] = {}
    for hid, rows in grouped.items():
        top_offer = rows[0]
        top_cost = int(round(float(top_offer.get("estimated_cost_cop") or 0)))
        top_saving = float(top_offer.get("saving_cop_month") or 0.0)
        zero_cost_rows = [
            r for r in rows if int(round(float(r.get("estimated_cost_cop") or 0))) <= 0
        ]
        zero_cost_saving = round(
            sum(float(r.get("saving_cop_month") or 0.0) for r in zero_cost_rows),
            2,
        )
        index[hid] = {
            "top_offer_id": str(top_offer["offer_id"]) if top_offer.get("offer_id") else None,
            "top_offer_title": str(top_offer["title"]) if top_offer.get("title") else None,
            "top_offer_cost_cop": top_cost,
            "top_offer_payback_months": compute_payback_months(top_cost, top_saving),
            "zero_cost_offers_count": len(zero_cost_rows),
            "zero_cost_saving_cop_month": zero_cost_saving,
            "top_offer": top_offer,
            "top_zero_cost_offer": zero_cost_rows[0] if zero_cost_rows else None,
        }
    return index


def build_app_push_copy(
    household_row: dict[str, Any],
    offer: dict[str, Any] | None,
    optimal_send_hour: int,
) -> tuple[str, str, str]:
    """Generate a deterministic, Sec. 13-compliant Spanish App EPM push notification."""
    creg_band = str(household_row.get("creg_band") or "")
    risk_level = str(household_row.get("tariff_risk_level") or "bajo")
    peak_hour_raw = household_row.get("personal_peak_hour")
    peak_hour = int(peak_hour_raw) if peak_hour_raw is not None else None
    peak_txt = f"{peak_hour:02d}:00" if peak_hour is not None else "hora punta"
    send_txt = f"{optimal_send_hour:02d}:00"

    offer_id = str(offer.get("offer_id") or "") if offer else ""
    offer_title = str(offer.get("title") or "Plan de ahorro EPM") if offer else "Plan de ahorro EPM"
    saving_cop = float(offer.get("saving_cop_month") or 0.0) if offer else 0.0
    saving_kwh = float(offer.get("saving_kwh_month") or 0.0) if offer else 0.0
    cost_cop = int(round(float(offer.get("estimated_cost_cop") or 0))) if offer else 0
    cost_tag = "sin costo inicial ($0)" if cost_cop <= 0 else f"inversión ref. ${cost_cop:,.0f}"

    if creg_band == "recargo_gt_110":
        priority_tier = "critica_creg"
        ratio_pct = float(household_row.get("creg_ratio_pct") or 110.0)
        title = f"Alerta CREG 101 120: evita recargo antes de las {peak_txt}"
        prepago_hint = (
            " Con Energía Prepago quedas exento de recargo."
            if offer_id == "PREPAGO" or risk_level == "alto"
            else ""
        )
        body = (
            f"Tu consumo está en {ratio_pct:.0f}% de tu meta diaria. Activa {offer_title} "
            f"({cost_tag}) antes de las {send_txt} para ahorrar ~${saving_cop:,.0f}/mes "
            f"({saving_kwh:.1f} kWh).{prepago_hint}"
        )
    elif risk_level == "alto":
        priority_tier = "alta_mora"
        title = f"Protege tu factura EPM antes de tu pico ({peak_txt})"
        body = (
            f"Detectamos exposición tarifaria alta. Programa tus cargas fuera de {peak_txt} y "
            f"activa {offer_title} ({cost_tag}) para aliviar ~${saving_cop:,.0f}/mes "
            f"({saving_kwh:.1f} kWh)."
        )
    else:
        priority_tier = "optimizacion_24h"
        title = f"Tip 24h EPM: optimiza tu pico de las {peak_txt}"
        body = (
            f"Tu mayor demanda ocurre a las {peak_txt}. Con {offer_title} ({cost_tag}) "
            f"puedes ahorrar ~${saving_cop:,.0f}/mes ({saving_kwh:.1f} kWh) y mejorar tu ICE."
        )

    return priority_tier, title[:72], body[:240]


def build_app_campaign_payload(
    households_df: pl.DataFrame,
    recs_df: pl.DataFrame,
    *,
    peak_hours: Sequence[int] = _DEFAULT_PEAK_HOURS,
    zero_cost_only: bool = False,
) -> dict[str, Any]:
    """Build prioritized EPM App push campaign payload for any filtered household cohort."""
    if households_df.is_empty():
        return {
            "total_households": 0,
            "zero_cost_households": 0,
            "creg_surcharge_households": 0,
            "total_expected_saving_kwh_month": 0.0,
            "total_expected_saving_cop_month": 0.0,
            "send_hour_distribution": [],
            "items": [],
        }

    scope_df = (
        households_df.filter(pl.col("coverage_status") == "sufficient")
        if "coverage_status" in households_df.columns
        else households_df
    )
    if scope_df.is_empty():
        scope_df = households_df

    fin_index = build_household_financial_index(recs_df)
    items: list[dict[str, Any]] = []
    hour_counts: Counter[int] = Counter()

    for row in scope_df.iter_rows(named=True):
        hid = str(row["household_id"])
        fin = fin_index.get(hid, {})
        chosen_offer = fin.get("top_zero_cost_offer") if zero_cost_only else fin.get("top_offer")
        if zero_cost_only and chosen_offer is None:
            continue

        peak_raw = row.get("personal_peak_hour")
        peak_hour = int(peak_raw) if peak_raw is not None else None
        send_hour = compute_optimal_send_hour(peak_hour, peak_hours=peak_hours)
        priority_tier, push_title, push_body = build_app_push_copy(row, chosen_offer, send_hour)

        offer_id = (
            str(chosen_offer["offer_id"]) if chosen_offer and chosen_offer.get("offer_id") else None
        )
        offer_title = (
            str(chosen_offer["title"])
            if chosen_offer and chosen_offer.get("title")
            else "Orientación de eficiencia horaria"
        )
        cost_cop = (
            int(round(float(chosen_offer.get("estimated_cost_cop") or 0))) if chosen_offer else 0
        )
        saving_kwh = (
            round(float(chosen_offer.get("saving_kwh_month") or 0.0), 2) if chosen_offer else 0.0
        )
        saving_cop = (
            round(float(chosen_offer.get("saving_cop_month") or 0.0), 2) if chosen_offer else 0.0
        )
        payback = compute_payback_months(cost_cop, saving_cop) if chosen_offer else None

        hour_counts[send_hour] += 1
        items.append(
            {
                "household_id": hid,
                "segment_label": str(row.get("segment_label") or "Sin segmento"),
                "priority_tier": priority_tier,
                "creg_band": str(row["creg_band"]) if row.get("creg_band") else None,
                "tariff_risk_level": str(row.get("tariff_risk_level") or "bajo"),
                "personal_peak_hour": peak_hour,
                "optimal_send_hour": send_hour,
                "send_window_label": format_send_window_label(send_hour, peak_hour),
                "offer_id": offer_id,
                "offer_title": offer_title,
                "estimated_cost_cop": cost_cop,
                "payback_months": payback,
                "expected_saving_kwh_month": saving_kwh,
                "expected_saving_cop_month": saving_cop,
                "push_title": push_title,
                "push_body": push_body,
            }
        )

    items.sort(
        key=lambda item: (
            _PRIORITY_RANK.get(item["priority_tier"], 9),
            -float(item["expected_saving_cop_month"]),
            item["household_id"],
        )
    )

    send_hour_distribution = [
        {"hour": h, "hour_label": f"{h:02d}:00", "count": hour_counts[h]}
        for h in sorted(hour_counts)
    ]

    return {
        "total_households": len(items),
        "zero_cost_households": sum(1 for it in items if int(it["estimated_cost_cop"]) <= 0),
        "creg_surcharge_households": sum(
            1 for it in items if it.get("creg_band") == "recargo_gt_110"
        ),
        "total_expected_saving_kwh_month": round(
            sum(float(it["expected_saving_kwh_month"]) for it in items), 2
        ),
        "total_expected_saving_cop_month": round(
            sum(float(it["expected_saving_cop_month"]) for it in items), 2
        ),
        "send_hour_distribution": send_hour_distribution,
        "items": items,
    }


def build_campaign_csv_text(items: list[dict[str, Any]]) -> str:
    """Serialize sanitized App EPM push campaign rows to CSV text."""
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(
        [
            "household_id",
            "priority_tier",
            "creg_band",
            "tariff_risk_level",
            "personal_peak_hour",
            "optimal_send_hour",
            "send_window_label",
            "offer_id",
            "offer_title",
            "estimated_cost_cop",
            "payback_months",
            "expected_saving_kwh_month",
            "expected_saving_cop_month",
            "push_title",
            "push_body",
        ]
    )
    for item in items:
        writer.writerow(
            [
                item["household_id"],
                item["priority_tier"],
                item.get("creg_band") or "",
                item["tariff_risk_level"],
                "" if item.get("personal_peak_hour") is None else item["personal_peak_hour"],
                item["optimal_send_hour"],
                item["send_window_label"],
                item.get("offer_id") or "",
                item["offer_title"],
                item["estimated_cost_cop"],
                "" if item.get("payback_months") is None else item["payback_months"],
                item["expected_saving_kwh_month"],
                item["expected_saving_cop_month"],
                item["push_title"],
                item["push_body"],
            ]
        )
    return sanitize_csv_text(buf.getvalue())
