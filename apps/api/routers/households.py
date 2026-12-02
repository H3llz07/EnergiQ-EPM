"""Individual household detail, personal action simulator, and local explainer router (Block B)."""

import json
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from apps.api.config import settings
from apps.api.deps import get_config, get_store
from apps.api.schemas import (
    AnomalyEvent,
    CregGoalSummary,
    DatasetMode,
    EndUseLayer1,
    EndUseLayer2Range,
    EndUsesTwoLayers,
    HourlyCurvePoint,
    HouseholdDetailResponse,
    HouseholdExplainRequest,
    HouseholdExplainResponse,
    HouseholdSimulateRequest,
    HouseholdSimulationResponse,
    IceSubIndices,
    RecommendationItem,
    RiskDriverAttribution,
    TariffRiskSummary,
)
from apps.api.store import ArtifactStore
from energiq.analytics.explainer import build_household_explanation
from energiq.analytics.simulation import simulate_household_actions
from energiq.config import EnergiQConfig

router = APIRouter(tags=["households"])


def _safe_json_list(raw: Any) -> list[Any]:
    """Parse serialized JSON ensuring the decoded payload is strictly a list."""
    if not isinstance(raw, str) or not raw.strip():
        return []
    try:
        parsed = json.loads(raw)
    except (ValueError, TypeError):
        return []
    return parsed if isinstance(parsed, list) else []


def _parse_risk_drivers(raw: Any) -> tuple[list[str], list[RiskDriverAttribution]]:
    items = _safe_json_list(raw)
    labels: list[str] = []
    attributions: list[RiskDriverAttribution] = []

    for item in items:
        if isinstance(item, dict) and {"feature", "label", "contribution", "direction"}.issubset(
            item.keys()
        ):
            direction = (
                "increases_risk" if str(item["direction"]) == "increases_risk" else "reduces_risk"
            )
            attr = RiskDriverAttribution(
                feature=str(item["feature"]),
                label=str(item["label"]),
                contribution=round(float(item["contribution"]), 4),
                direction=direction,
            )
            attributions.append(attr)
            labels.append(attr.label)
        elif item is not None:
            labels.append(str(item))

    return labels[:3], attributions[:4]


def _load_household_base(
    store: ArtifactStore,
    household_id: str,
) -> tuple[dict[str, Any], list[dict[str, Any]], DatasetMode]:
    dataset_mode = store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    hh_row = store.load_household_row(household_id)
    if hh_row is None:
        raise HTTPException(
            status_code=404,
            detail=f"Hogar '{household_id}' no encontrado en el conjunto de datos actual.",
        )
    hh_recs = store.load_household_recommendations(household_id)[:3]
    return hh_row, hh_recs, dataset_mode


@router.get("/api/households/{household_id}", response_model=HouseholdDetailResponse)
def get_household_detail(
    household_id: str,
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> HouseholdDetailResponse:
    hh_row, hh_recs, dataset_mode = _load_household_base(store, household_id)
    hh_hourly = store.load_household_profile(household_id)
    raw_anomalies = store.load_household_anomalies(household_id)

    hourly_curve: list[HourlyCurvePoint] = [
        HourlyCurvePoint(
            hour=int(pt["hour"]),
            hour_label=f"{int(pt['hour']):02d}:00",
            household_kwh=round(float(pt["household_kwh"]), 4),
            segment_avg_kwh=round(float(pt.get("segment_avg_kwh") or 0.0), 4),
            is_anomaly=bool(pt.get("is_anomaly", False)),
        )
        for pt in hh_hourly.iter_rows(named=True)
    ]

    anomaly_total_count = len(raw_anomalies)
    sorted_anomalies = sorted(
        raw_anomalies,
        key=lambda ev: str(ev["timestamp"]),
        reverse=True,
    )
    sorted_anomalies.sort(
        key=lambda ev: abs(float(ev["z_score"])),
        reverse=True,
    )
    top_anomalies = sorted_anomalies[:24]

    anomalies: list[AnomalyEvent] = [
        AnomalyEvent(
            timestamp=str(ev["timestamp"]),
            hour=int(ev["hour"]),
            observed_kwh=round(float(ev["observed_kwh"]), 4),
            expected_kwh=round(float(ev["expected_kwh"]), 4),
            z_score=round(float(ev["z_score"]), 2),
            reason=str(ev["reason"]),
        )
        for ev in top_anomalies
    ]

    layer2_raw_items = [
        item
        for item in _safe_json_list(hh_row.get("end_use_layer2_json"))
        if isinstance(item, dict)
    ]
    risk_drivers, risk_attributions = _parse_risk_drivers(hh_row.get("risk_drivers_json"))
    risk_score_val = round(float(hh_row.get("tariff_risk_score") or 0.0), 2)
    delinquency_prob = round(
        float(
            hh_row.get("delinquency_probability")
            if hh_row.get("delinquency_probability") is not None
            else min(0.99, max(0.0, risk_score_val / 100.0))
        ),
        4,
    )

    ice_raw = hh_row.get("ice_score")
    curva_raw = hh_row.get("curva_punta")
    estab_raw = hh_row.get("estabilidad")
    carga_raw = hh_row.get("carga_base")
    calidad_raw = hh_row.get("calidad_electrica")

    days_observed_raw = hh_row.get("days_observed")
    days_observed = int(days_observed_raw) if days_observed_raw is not None else None
    personal_peak_hour_raw = hh_row.get("personal_peak_hour")
    personal_peak_kw_raw = hh_row.get("personal_peak_kw")
    creg_meta_raw = hh_row.get("creg_meta_daily_kwh")
    creg_summary = (
        CregGoalSummary(
            meta_daily_kwh=round(float(creg_meta_raw), 2),
            recent_daily_kwh=round(float(hh_row.get("creg_recent_daily_kwh") or 0.0), 2),
            ratio_pct=round(float(hh_row.get("creg_ratio_pct") or 0.0), 1),
            band=str(hh_row.get("creg_band") or "neutral_90_110"),
            excess_kwh_month=round(float(hh_row.get("creg_excess_kwh_month") or 0.0), 2),
            surcharge_factor=round(float(hh_row.get("creg_surcharge_factor") or 1.30), 2),
        )
        if creg_meta_raw is not None
        else None
    )

    return HouseholdDetailResponse(
        dataset_mode=dataset_mode,
        household_id=str(hh_row["household_id"]),
        segment=str(hh_row.get("segment") or "sin_cobertura"),
        segment_label=str(hh_row.get("segment_label") or "Sin cobertura"),
        peer_group=str(hh_row.get("peer_group") or "Portafolio global"),
        coverage_status=str(hh_row.get("coverage_status") or "insufficient"),
        ice_score=round(float(ice_raw), 2) if ice_raw is not None else None,
        subindices=IceSubIndices(
            curva_punta=round(float(curva_raw), 2) if curva_raw is not None else None,
            estabilidad=round(float(estab_raw), 2) if estab_raw is not None else None,
            carga_base=round(float(carga_raw), 2) if carga_raw is not None else None,
            calidad_electrica=round(float(calidad_raw), 2) if calidad_raw is not None else None,
        ),
        tariff_risk=TariffRiskSummary(
            score=risk_score_val,
            level=hh_row.get("tariff_risk_level") or "bajo",
            current_bill_cop=round(float(hh_row.get("current_bill_cop") or 0.0), 2),
            projected_bill_increase_cop=round(
                float(hh_row.get("projected_bill_increase_cop") or 0.0), 2
            ),
            days_overdue=int(hh_row.get("days_overdue") or 0),
            delinquency_probability=delinquency_prob,
            risk_drivers=risk_drivers,
            risk_driver_attributions=risk_attributions,
        ),
        monthly_kwh=round(float(hh_row.get("monthly_kwh") or 0.0), 2),
        days_observed=days_observed,
        anomaly_total_count=anomaly_total_count,
        personal_peak_hour=int(personal_peak_hour_raw)
        if personal_peak_hour_raw is not None
        else None,
        personal_peak_kw=round(float(personal_peak_kw_raw), 3)
        if personal_peak_kw_raw is not None
        else None,
        peak_regime=str(hh_row["peak_regime"]) if hh_row.get("peak_regime") else None,
        creg_101_120=creg_summary,
        peak_hours=list(cfg.el_nino.peak_hours),
        hourly_curve=hourly_curve,
        anomalies=anomalies,
        end_uses=EndUsesTwoLayers(
            layer_1_measured=EndUseLayer1(
                carga_base_pct=round(float(hh_row.get("carga_base_pct") or 0.0), 2),
                bloque_diurno_pct=round(float(hh_row.get("bloque_diurno_pct") or 0.0), 2),
                pico_nocturno_pct=round(float(hh_row.get("pico_nocturno_pct") or 0.0), 2),
                componente_reactiva_o_picos_pct=round(
                    float(hh_row.get("componente_reactiva_o_picos_pct") or 0.0), 2
                ),
                carga_base_kwh_month=round(float(hh_row.get("carga_base_kwh_month") or 0.0), 2),
                bloque_diurno_kwh_month=round(
                    float(hh_row.get("bloque_diurno_kwh_month") or 0.0), 2
                ),
                pico_nocturno_kwh_month=round(
                    float(hh_row.get("pico_nocturno_kwh_month") or 0.0), 2
                ),
                componente_reactiva_o_picos_kwh_month=round(
                    float(hh_row.get("componente_reactiva_o_picos_kwh_month") or 0.0), 2
                ),
                carga_base_cop_month=round(float(hh_row.get("carga_base_cop_month") or 0.0), 0),
                bloque_diurno_cop_month=round(
                    float(hh_row.get("bloque_diurno_cop_month") or 0.0), 0
                ),
                pico_nocturno_cop_month=round(
                    float(hh_row.get("pico_nocturno_cop_month") or 0.0), 0
                ),
                componente_reactiva_o_picos_cop_month=round(
                    float(hh_row.get("componente_reactiva_o_picos_cop_month") or 0.0), 0
                ),
            ),
            layer_2_orientative=[EndUseLayer2Range(**item) for item in layer2_raw_items],
            coherence_score=round(float(hh_row.get("coherence_score") or 0.0), 3),
            methodology_note=cfg.end_use_proxies.methodology_note,
        ),
        recommendations=[
            RecommendationItem(
                offer_id=str(r["offer_id"]),
                title=str(r["title"]),
                category=str(r["category"]),
                description=str(r["description"]),
                saving_kwh_month=round(float(r["saving_kwh_month"]), 2),
                saving_cop_month=round(float(r["saving_cop_month"]), 2),
                peak_reduction_kw=round(float(r["peak_reduction_kw"]), 4),
                estimated_cost_cop=int(r["estimated_cost_cop"]),
                rule_reason=str(r["rule_reason"]),
                trigger_signal=str(r.get("trigger_signal") or ""),
                trigger_signal_label=str(r.get("trigger_signal_label") or ""),
                linked_nilm_signal_key=str(r.get("linked_nilm_signal_key") or ""),
                projected_ice_delta=round(float(r.get("projected_ice_delta") or 0.0), 1),
            )
            for r in hh_recs
        ],
    )


@router.post("/api/households/{household_id}/simulate", response_model=HouseholdSimulationResponse)
def simulate_household(
    household_id: str,
    payload: HouseholdSimulateRequest,
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> HouseholdSimulationResponse:
    hh_row, hh_recs, _ = _load_household_base(store, household_id)
    payment_model = store.load_payment_model()
    result = simulate_household_actions(
        household=hh_row,
        recommendations=hh_recs,
        selected_offer_ids=payload.selected_offer_ids,
        collective_cohort=cfg.el_nino.cohort_scale_households,
        payment_model=payment_model,
    )
    return HouseholdSimulationResponse(**result)


@router.post("/api/households/{household_id}/explain", response_model=HouseholdExplainResponse)
def explain_household(
    household_id: str,
    payload: HouseholdExplainRequest,
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> HouseholdExplainResponse:
    hh_row, hh_recs, _ = _load_household_base(store, household_id)
    payment_model = store.load_payment_model()
    result = build_household_explanation(
        household=hh_row,
        recommendations=hh_recs,
        question_key=payload.question_key,
        selected_offer_ids=payload.selected_offer_ids,
        collective_cohort=cfg.el_nino.cohort_scale_households,
        payment_model=payment_model,
    )
    return HouseholdExplainResponse(**result)
