from pathlib import Path

import polars as pl
import pytest

from energiq.analytics.explainer import build_household_explanation
from energiq.analytics.simulation import simulate_el_nino, simulate_household_actions
from energiq.config import EnergiQConfig


def _mock_portfolio_for_el_nino() -> tuple[pl.DataFrame, pl.DataFrame]:
    n = 100
    hh_ids = [f"HH_{i:04d}" for i in range(1, n + 1)]
    df = pl.DataFrame(
        {
            "household_id": hh_ids,
            "coverage_status": ["sufficient"] * n,
            "monthly_kwh": [300.0] * n,
            "peak_kw": [1.0] * n,
            "tariff_risk_score": [55.0 if i <= 25 else 20.0 for i in range(1, n + 1)],
            "tariff_risk_level": ["alto" if i <= 25 else "bajo" for i in range(1, n + 1)],
            "current_bill_cop": [267000.0] * n,
            "days_overdue": [15 if i <= 25 else 0 for i in range(1, n + 1)],
        }
    )
    hourly_rows = []
    for hid in hh_ids:
        for h in range(24):
            kw = 1.0 if h in (18, 19, 20) else 0.35
            hourly_rows.append({"household_id": hid, "hour": h, "household_kwh": kw})
    return df, pl.DataFrame(hourly_rows)


def test_simulate_el_nino_exact_units_and_bounds():
    cfg = EnergiQConfig.load(Path("configs"))
    df, hourly = _mock_portfolio_for_el_nino()

    # Review Focus #3: 100 households * 1.0 kW peak * 20% shift * 50% adoption / 1000 == 0.010 MW
    res = simulate_el_nino(
        df,
        hourly,
        {
            "preset": "personalizado",
            "adoption_rate": 0.50,
            "peak_shift_pct": 0.20,
            "tariff_increase_pct": 0.15,
            "horizon_months": 6,
        },
        cfg.el_nino,
    )
    assert res["sample_avoided_peak_mw"] == pytest.approx(0.010, abs=1e-6)
    assert res["sample_saved_gwh"] > 0.0
    assert res["cohort_avoided_peak_mw"] > res["sample_avoided_peak_mw"]
    assert res["projected_high_risk_households"] >= 25
    assert res["protected_households_from_mora"] >= 0
    assert len(res["segment_contributions"]) >= 1
    assert len(res["hourly_curve"]) == 24

    # Adoption = 0.0 must yield exactly 0.0 MW and 0.0 GWh
    zero_res = simulate_el_nino(
        df,
        hourly,
        {
            "preset": "personalizado",
            "adoption_rate": 0.0,
            "peak_shift_pct": 0.25,
            "tariff_increase_pct": 0.0,
            "horizon_months": 6,
        },
        cfg.el_nino,
    )
    assert zero_res["sample_avoided_peak_mw"] == 0.0
    assert zero_res["sample_saved_gwh"] == 0.0
    assert zero_res["cohort_avoided_peak_mw"] == 0.0
    assert zero_res["cohort_saved_gwh"] == 0.0


def test_simulate_household_actions_and_deterministic_explainer():
    household = {
        "household_id": "HH_0001",
        "ice_score": 64.5,
        "segment_label": "Pico nocturno marcado",
        "monthly_kwh": 240.0,
        "peak_kw": 0.95,
        "curva_punta": 42.0,
        "estabilidad": 78.0,
        "carga_base": 71.0,
        "calidad_electrica": 80.0,
        "tariff_risk_score": 68.0,
        "tariff_risk_level": "alto",
        "current_bill_cop": 213600.0,
        "projected_bill_increase_cop": 32040.0,
    }
    recs = [
        {
            "offer_id": "OFF_PEAK_SHIFT",
            "title": "Desplazamiento de cargas fuera de punta",
            "saving_kwh_month": 14.4,
            "saving_cop_month": 12816.0,
            "peak_reduction_kw": 0.21,
        },
        {
            "offer_id": "OFF_LED_UPGRADE",
            "title": "Migración a iluminación LED",
            "saving_kwh_month": 13.2,
            "saving_cop_month": 11748.0,
            "peak_reduction_kw": 0.11,
        },
    ]

    sim = simulate_household_actions(household, recs, ["OFF_PEAK_SHIFT", "OFF_LED_UPGRADE"])
    assert sim["saving_kwh_month"] == pytest.approx(27.6, rel=1e-3)
    assert sim["saving_cop_month"] == pytest.approx(24564.0, rel=1e-3)
    assert sim["new_estimated_bill_cop"] == pytest.approx(213600.0 - 24564.0, rel=1e-3)
    assert sim["collective_mw_if_adopted"] > 0.0
    assert sim["projected_ice_score"] >= household["ice_score"]
    assert 0.0 <= sim["projected_delinquency_probability"] <= 1.0

    for qk in ("why_ice", "why_offers", "el_nino_impact", "tariff_shock"):
        exp = build_household_explanation(
            household, recs, question_key=qk, selected_offer_ids=["OFF_PEAK_SHIFT"]
        )
        assert exp["household_id"] == "HH_0001"
        assert exp["question_key"] == qk
        assert len(exp["explanation"]) > 20
        assert exp["key_numbers"]["ice_score"] == 64.5
