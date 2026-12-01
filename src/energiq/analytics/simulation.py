"""El Niño portfolio simulation and individual household action simulation."""

from typing import Any

import numpy as np
import polars as pl

from energiq.analytics.tariff_risk import predict_calibrated_probability
from energiq.config import ElNinoScenariosConfig

MAX_HOUSEHOLD_SAVING_RATIO = 0.55
DEFAULT_COLLECTIVE_COHORT = 250_000
MODEL_HIGH_RISK_PROB = 0.45


def _build_model_feature_matrix(
    df: pl.DataFrame,
    feature_names: list[str],
    bill_scale: float,
    *,
    bill_multiplier: float = 1.0,
    trend_delta: float = 0.0,
    peak_multiplier: float = 1.0,
) -> np.ndarray:
    """Assemble feature matrix aligned with payment_model.json for counterfactual evaluation."""
    n = df.height
    cols: list[np.ndarray] = []
    safe_scale = max(1.0, bill_scale)
    current_bill = (
        df["current_bill_cop"].fill_null(0.0).to_numpy().astype(np.float64)
        if "current_bill_cop" in df.columns
        else np.zeros(n, dtype=np.float64)
    )
    days_overdue = (
        df["days_overdue"].fill_null(0).to_numpy().astype(np.float64)
        if "days_overdue" in df.columns
        else np.zeros(n, dtype=np.float64)
    )

    for fname in feature_names:
        if fname in df.columns:
            arr = df[fname].fill_null(0.0).to_numpy().astype(np.float64)
            if fname == "peak_share":
                arr = np.clip(arr * peak_multiplier, 0.0, 1.0)
        elif fname == "_bill_ratio":
            arr = np.clip((current_bill * bill_multiplier) / safe_scale, 0.0, 2.5)
        elif fname == "_bill_trend":
            arr = np.clip(trend_delta, -0.5, 1.0) * np.ones(n, dtype=np.float64)
        elif fname == "_subsidy_share":
            arr = np.full(n, 0.12, dtype=np.float64)
        elif fname == "_prior_overdue_norm":
            arr = np.clip(days_overdue / 30.0, 0.0, 1.0)
        else:
            arr = np.zeros(n, dtype=np.float64)
        cols.append(arr)
    return np.nan_to_num(np.column_stack(cols), nan=0.0)


def simulate_el_nino(
    households_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame | None,
    params: dict[str, Any],
    config: ElNinoScenariosConfig,
    payment_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Simulate avoided peak MW, curve-consistent GWh, model-backed mora, and segment shares."""
    preset = str(params.get("preset", "base"))
    if preset in config.presets and preset != "personalizado":
        p_cfg = config.presets[preset]
        adoption_rate = float(params.get("adoption_rate", p_cfg.adoption_rate))
        peak_shift_pct = float(params.get("peak_shift_pct", p_cfg.peak_shift_pct))
        tariff_increase_pct = float(params.get("tariff_increase_pct", p_cfg.tariff_increase_pct))
    else:
        adoption_rate = float(params.get("adoption_rate", 0.30))
        peak_shift_pct = float(params.get("peak_shift_pct", 0.22))
        tariff_increase_pct = float(params.get("tariff_increase_pct", 0.15))

    adoption_rate = max(0.0, min(1.0, adoption_rate))
    peak_shift_pct = max(0.0, min(1.0, peak_shift_pct))
    tariff_increase_pct = max(0.0, min(1.0, tariff_increase_pct))
    horizon_months = max(1, int(params.get("horizon_months", config.horizon_months)))

    suff = households_df.filter(pl.col("coverage_status") == "sufficient")
    n_suff = max(1, suff.height)

    if "peak_kw" in suff.columns:
        suff_with_peak = suff.with_columns(pl.col("peak_kw").fill_null(0.0).alias("_hh_peak_kw"))
    elif hourly_profiles_df is not None and not hourly_profiles_df.is_empty():
        peak_by_hh = (
            hourly_profiles_df.filter(pl.col("hour").is_in(config.peak_hours))
            .group_by("household_id")
            .agg(pl.col("household_kwh").mean().alias("_hh_peak_kw"))
        )
        suff_with_peak = suff.join(peak_by_hh, on="household_id", how="left").with_columns(
            pl.col("_hh_peak_kw").fill_null(0.0)
        )
    else:
        suff_with_peak = suff.with_columns(
            (pl.col("monthly_kwh").fill_null(0.0) / 720.0 * 1.45).alias("_hh_peak_kw")
        )

    total_peak_kw = float(suff_with_peak["_hh_peak_kw"].sum())
    total_monthly_kwh = float(suff["monthly_kwh"].fill_null(0.0).sum())

    # 24h baseline vs flexible curve (constructed first so saved GWh matches curve integral)
    peak_set = set(config.peak_hours)
    off_peak_hours = [h for h in range(24) if h not in peak_set and h >= 6]
    hourly_curve: list[dict[str, Any]] = []

    if hourly_profiles_df is not None and not hourly_profiles_df.is_empty():
        agg_24h = (
            hourly_profiles_df.join(suff.select("household_id"), on="household_id", how="inner")
            .group_by("hour")
            .agg(pl.col("household_kwh").sum().alias("baseline_kw"))
            .sort("hour")
        )
        base_map = {int(r["hour"]): float(r["baseline_kw"]) for r in agg_24h.iter_rows(named=True)}
    else:
        avg_kw = (total_monthly_kwh / 720.0) if total_monthly_kwh > 0 else 0.0
        base_map = {h: (total_peak_kw if h in peak_set else avg_kw * 0.85) for h in range(24)}

    total_peak_kw_curve = sum(base_map.get(h, 0.0) for h in peak_set)
    # 65% of shifted peak-window energy is reallocated to off-peak; 35% is net conserved
    reallocated_total_kw = total_peak_kw_curve * peak_shift_pct * adoption_rate * 0.65
    valley_add_per_hour = reallocated_total_kw / max(1, len(off_peak_hours))

    daily_saved_kwh = 0.0
    for h in range(24):
        base_kw = round(base_map.get(h, 0.0), 3)
        if h in peak_set:
            flex_kw = round(max(0.0, base_kw * (1.0 - peak_shift_pct * adoption_rate)), 3)
        elif h in off_peak_hours:
            flex_kw = round(base_kw + valley_add_per_hour, 3)
        else:
            flex_kw = base_kw
        daily_saved_kwh += base_kw - flex_kw
        hourly_curve.append(
            {
                "hour": h,
                "hour_label": f"{h:02d}:00",
                "baseline_kw": base_kw,
                "flexible_kw": flex_kw,
            }
        )

    daily_saved_kwh = max(0.0, daily_saved_kwh)
    sample_avoided_peak_mw = round((total_peak_kw * peak_shift_pct * adoption_rate) / 1000.0, 6)
    sample_saved_gwh = round((daily_saved_kwh * 30.0 * horizon_months) / 1_000_000.0, 6)

    scale_factor = float(config.cohort_scale_households) / float(n_suff)
    cohort_avoided_peak_mw = round(sample_avoided_peak_mw * scale_factor, 3)
    cohort_saved_gwh = round(sample_saved_gwh * scale_factor, 3)

    avg_hh_peak = (total_peak_kw / n_suff) if total_peak_kw > 0 else 0.5
    equivalent_peak_homes = (
        int(round((cohort_avoided_peak_mw * 1000.0) / max(0.2, avg_hh_peak)))
        if cohort_avoided_peak_mw > 0.0
        else 0
    )

    # Model-backed tariff shock & relief evaluation (uses serialized OOF-calibrated logistic model)
    has_model = bool(
        payment_model
        and payment_model.get("supervised_model_used")
        and payment_model.get("fold_calibrators")
        and not suff.is_empty()
    )
    if has_model:
        assert payment_model is not None
        feat_names = list(payment_model["feature_names"])
        bill_scale = float(payment_model.get("bill_scale") or 300_000.0)
        X_stressed = _build_model_feature_matrix(
            suff,
            feat_names,
            bill_scale,
            bill_multiplier=1.0 + tariff_increase_pct,
            trend_delta=tariff_increase_pct,
        )
        stressed_probs = predict_calibrated_probability(payment_model, X_stressed)
        projected_high_risk = int((stressed_probs >= MODEL_HIGH_RISK_PROB).sum())

        if adoption_rate <= 0.0 or peak_shift_pct <= 0.0:
            protected_households = 0
        else:
            avg_peak_share = (
                float(suff["peak_share"].fill_null(0.22).mean() or 0.22)
                if "peak_share" in suff.columns
                else 0.22
            )
            bill_relief_frac = min(
                0.45, avg_peak_share * peak_shift_pct * 0.35 + peak_shift_pct * 0.15
            )
            X_relieved = _build_model_feature_matrix(
                suff,
                feat_names,
                bill_scale,
                bill_multiplier=max(0.5, (1.0 + tariff_increase_pct) * (1.0 - bill_relief_frac)),
                trend_delta=max(-0.3, tariff_increase_pct - bill_relief_frac),
                peak_multiplier=max(0.4, 1.0 - peak_shift_pct * 0.65),
            )
            relieved_probs = predict_calibrated_probability(payment_model, X_relieved)
            # Adopters among stressed high-risk households who cross below threshold
            crossed = (
                (stressed_probs >= MODEL_HIGH_RISK_PROB) & (relieved_probs < MODEL_HIGH_RISK_PROB)
            ).sum()
            protected_households = int(round(float(crossed) * adoption_rate * scale_factor))
    else:
        base_risk = suff["tariff_risk_score"].fill_null(0.0)
        stressed_scores = (base_risk + tariff_increase_pct * 80.0).clip(0.0, 100.0)
        projected_high_risk = int((stressed_scores >= 55.0).sum())

        relief_points = adoption_rate * peak_shift_pct * 55.0
        relieved_scores = (stressed_scores - relief_points).clip(0.0, 100.0)
        if adoption_rate <= 0.0 or peak_shift_pct <= 0.0:
            protected_households = 0
        else:
            protected_sample = int(((stressed_scores >= 55.0) & (relieved_scores < 55.0)).sum())
            protected_households = int(round(protected_sample * scale_factor))

    # Breakdown of avoided peak MW by segment
    if "segment" in suff_with_peak.columns:
        seg_col = pl.col("segment").fill_null("general")
        lbl_col = (
            pl.col("segment_label").fill_null("General")
            if "segment_label" in suff_with_peak.columns
            else seg_col.alias("segment_label")
        )
        seg_agg = (
            suff_with_peak.with_columns(seg_col.alias("_seg"), lbl_col.alias("_seg_label"))
            .group_by("_seg")
            .agg(
                pl.col("_seg_label").first().alias("label"),
                pl.len().alias("households_count"),
                pl.col("_hh_peak_kw").sum().alias("_seg_peak_kw"),
            )
            .sort("_seg_peak_kw", descending=True)
        )
    else:
        seg_agg = pl.DataFrame(
            {
                "_seg": ["general"],
                "label": ["Cohorte residencial"],
                "households_count": [suff.height],
                "_seg_peak_kw": [total_peak_kw],
            }
        )

    segment_contributions: list[dict[str, Any]] = []
    for row in seg_agg.iter_rows(named=True):
        seg_peak_kw = float(row["_seg_peak_kw"] or 0.0)
        seg_mw = round((seg_peak_kw * peak_shift_pct * adoption_rate * scale_factor) / 1000.0, 2)
        share = round((seg_peak_kw / total_peak_kw) * 100.0, 1) if total_peak_kw > 0 else 0.0
        segment_contributions.append(
            {
                "segment": str(row["_seg"]),
                "label": str(row["label"]),
                "households_count": int(row["households_count"]),
                "avoided_peak_mw": seg_mw,
                "share_pct": share,
            }
        )

    peak_start = f"{min(config.peak_hours):02d}:00"
    peak_end = f"{max(config.peak_hours) + 1:02d}:00"
    assumptions = [
        f"Ventana punta oficial simulada: {peak_start}–{peak_end}.",
        (
            f"Horizonte: {horizon_months} meses; "
            f"tasa de adopción simulada: {adoption_rate * 100:.0f}%."
        ),
        (
            f"Proyección de cohorte escalada linealmente desde {suff.height} hogares suficientes "
            f"a {config.cohort_scale_households:,} hogares."
        ),
        (
            "Ahorro en GWh consistente con el área neta reducida en punta (35% conservación "
            "neta y 65% desplazamiento a valle); potencial técnico simulado."
        ),
    ]

    return {
        "preset": preset,
        "sample_households": suff.height,
        "sample_avoided_peak_mw": sample_avoided_peak_mw,
        "sample_saved_gwh": sample_saved_gwh,
        "cohort_scale_households": config.cohort_scale_households,
        "cohort_avoided_peak_mw": cohort_avoided_peak_mw,
        "cohort_saved_gwh": cohort_saved_gwh,
        "projected_high_risk_households": projected_high_risk,
        "protected_households_from_mora": protected_households,
        "equivalent_peak_homes": equivalent_peak_homes,
        "segment_contributions": segment_contributions,
        "peak_hours": list(config.peak_hours),
        "hourly_curve": hourly_curve,
        "assumptions": assumptions,
    }


def build_el_nino_scenarios_rows(
    households_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame | None,
    config: ElNinoScenariosConfig,
    payment_model: dict[str, Any] | None = None,
) -> list[list[Any]]:
    """Build canonical CSV rows for all configured El Niño presets (shared by pipeline & API)."""
    rows: list[list[Any]] = [
        [
            "escenario",
            "tipo_dato",
            "tasa_adopcion",
            "desplazamiento_punta",
            "alza_tarifaria",
            "muestra_hogares",
            "muestra_mw_evitados_punta",
            "muestra_gwh_ahorrados",
            "cohorte_hogares",
            "cohorte_mw_evitados_punta",
            "cohorte_gwh_ahorrados",
            "clientes_riesgo_tarifario_alto",
            "hogares_protegidos_mora",
            "hogares_equivalentes_punta",
        ]
    ]
    for key, preset in config.presets.items():
        sim = simulate_el_nino(
            households_df=households_df,
            hourly_profiles_df=hourly_profiles_df,
            params={
                "preset": key,
                "adoption_rate": preset.adoption_rate,
                "peak_shift_pct": preset.peak_shift_pct,
                "tariff_increase_pct": preset.tariff_increase_pct,
                "horizon_months": config.horizon_months,
            },
            config=config,
            payment_model=payment_model,
        )
        rows.append(
            [
                preset.label,
                "Potencial tecnico simulado (no ahorro observado)",
                preset.adoption_rate,
                preset.peak_shift_pct,
                preset.tariff_increase_pct,
                sim["sample_households"],
                sim["sample_avoided_peak_mw"],
                sim["sample_saved_gwh"],
                sim["cohort_scale_households"],
                sim["cohort_avoided_peak_mw"],
                sim["cohort_saved_gwh"],
                sim["projected_high_risk_households"],
                sim["protected_households_from_mora"],
                sim["equivalent_peak_homes"],
            ]
        )
    return rows


def simulate_household_actions(
    household: dict[str, Any],
    recommendations: list[dict[str, Any]],
    selected_offer_ids: list[str],
    collective_cohort: int = DEFAULT_COLLECTIVE_COHORT,
    payment_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Simulate monthly kWh, COP savings, projected ICE gain, and model-backed mora reduction."""
    selected_set = set(selected_offer_ids)
    chosen = [r for r in recommendations if str(r.get("offer_id")) in selected_set]

    monthly_kwh = float(household.get("monthly_kwh") or 0.0)
    current_bill = float(household.get("current_bill_cop") or 0.0)
    base_ice = float(household.get("ice_score") or 0.0)
    base_prob = float(
        household.get("delinquency_probability")
        or (float(household.get("tariff_risk_score") or 0.0) / 100.0)
    )

    effective_tariff = (
        (current_bill / monthly_kwh) if monthly_kwh > 0 and current_bill > 0 else 890.0
    )

    raw_saving_kwh = sum(float(r.get("saving_kwh_month") or 0.0) for r in chosen)
    max_saving_kwh = monthly_kwh * MAX_HOUSEHOLD_SAVING_RATIO
    saving_kwh = round(min(raw_saving_kwh, max_saving_kwh), 2) if monthly_kwh > 0 else 0.0

    raw_saving_cop = sum(float(r.get("saving_cop_month") or 0.0) for r in chosen)
    if raw_saving_kwh > 0 and saving_kwh < raw_saving_kwh:
        saving_cop = round(saving_kwh * effective_tariff, 2)
    else:
        saving_cop = round(min(raw_saving_cop, current_bill * MAX_HOUSEHOLD_SAVING_RATIO), 2)

    new_bill = round(max(0.0, current_bill - saving_cop), 2)
    peak_reduction_kw = round(sum(float(r.get("peak_reduction_kw") or 0.0) for r in chosen), 4)
    collective_mw = round((peak_reduction_kw * collective_cohort) / 1000.0, 2)

    ice_gain = sum(float(r.get("projected_ice_delta") or 2.2) for r in chosen) * 0.85
    projected_ice = round(min(100.0, base_ice + ice_gain), 1) if chosen else round(base_ice, 1)

    relief_ratio = (saving_cop / current_bill) if current_bill > 0 else 0.0
    if (
        chosen
        and payment_model
        and payment_model.get("supervised_model_used")
        and payment_model.get("fold_calibrators")
    ):
        hh_peak = float(household.get("peak_kw") or 0.5)
        peak_red_frac = min(0.55, peak_reduction_kw / max(0.2, hh_peak))
        hh_row_df = pl.DataFrame(
            [
                {
                    **{
                        k: v for k, v in household.items() if isinstance(v, (int, float, str, bool))
                    },
                    "current_bill_cop": new_bill,
                }
            ]
        )
        X_new = _build_model_feature_matrix(
            hh_row_df,
            list(payment_model["feature_names"]),
            float(payment_model.get("bill_scale") or 300_000.0),
            bill_multiplier=1.0,
            trend_delta=-relief_ratio,
            peak_multiplier=max(0.45, 1.0 - peak_red_frac),
        )
        model_prob = float(predict_calibrated_probability(payment_model, X_new)[0])
        projected_prob = round(min(base_prob, model_prob) if relief_ratio > 0 else model_prob, 4)
    else:
        projected_prob = (
            round(max(0.01, base_prob * max(0.45, 1.0 - 1.3 * relief_ratio)), 4)
            if chosen
            else round(min(0.99, max(0.0, base_prob)), 4)
        )

    return {
        "household_id": str(household["household_id"]),
        "selected_offer_ids": [str(r["offer_id"]) for r in chosen],
        "saving_kwh_month": saving_kwh,
        "saving_cop_month": saving_cop,
        "new_estimated_bill_cop": new_bill,
        "peak_reduction_kw": peak_reduction_kw,
        "collective_mw_if_adopted": collective_mw,
        "projected_ice_score": projected_ice,
        "projected_delinquency_probability": projected_prob,
    }
