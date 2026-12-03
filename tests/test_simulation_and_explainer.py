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
    for seg in res["segment_contributions"]:
        assert "avg_peak_kw" in seg
        assert seg["avg_peak_kw"] == pytest.approx(1.0, abs=1e-6)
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
    expected_eff_frac = 1.0 - (1.0 - 14.4 / 240.0) * (1.0 - 13.2 / 240.0)
    expected_kwh = round(240.0 * expected_eff_frac, 2)
    expected_cop = round(24564.0 * (expected_kwh / 27.6), 2)
    assert sim["saving_kwh_month"] < 27.6
    assert sim["saving_kwh_month"] == pytest.approx(expected_kwh, rel=1e-3)
    assert sim["saving_cop_month"] == pytest.approx(expected_cop, rel=1e-3)
    assert sim["new_estimated_bill_cop"] == pytest.approx(213600.0 - expected_cop, rel=1e-3)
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


def test_simulate_el_nino_monotonicity_and_deterministic_ci90():
    cfg = EnergiQConfig.load(Path("configs"))
    df, hourly = _mock_portfolio_for_el_nino()
    df = df.with_columns(
        pl.Series("peak_share", [0.35 if i <= 25 else 0.18 for i in range(1, 101)]),
        pl.Series("subsidy_share", [0.22 if i <= 25 else 0.05 for i in range(1, 101)]),
        pl.Series("delinquency_probability", [0.62 if i <= 25 else 0.15 for i in range(1, 101)]),
    )
    payment_model = {
        "supervised_model_used": True,
        "model_family": "monotonic_logistic",
        "feature_names": [
            "peak_share",
            "_bill_ratio",
            "_subsidy_share",
            "_bill_trend",
            "_prior_overdue_norm",
        ],
        "bill_scale": 300_000.0,
        "fold_calibrators": [
            {
                "scaler_mean": [0.22, 0.8, 0.1, 0.0, 0.2],
                "scaler_scale": [0.1, 0.3, 0.1, 0.2, 0.3],
                "coef": [0.35, 0.45, 0.15, 0.30, 0.85],
                "intercept": -0.2,
                "calibrator_a": -1.2,
                "calibrator_b": 0.0,
            }
        ],
    }

    # Deterministic CI 90%
    r1 = simulate_el_nino(df, hourly, {"preset": "base"}, cfg.el_nino, payment_model=payment_model)
    r2 = simulate_el_nino(df, hourly, {"preset": "base"}, cfg.el_nino, payment_model=payment_model)
    assert r1["avoided_peak_mw_ci90"] == r2["avoided_peak_mw_ci90"]
    assert r1["saved_gwh_ci90"] == r2["saved_gwh_ci90"]
    assert (
        r1["avoided_peak_mw_ci90"]["lower"]
        <= r1["cohort_avoided_peak_mw"]
        <= r1["avoided_peak_mw_ci90"]["upper"]
    )
    assert r1["saved_gwh_ci90"]["lower"] <= r1["cohort_saved_gwh"] <= r1["saved_gwh_ci90"]["upper"]
    assert r1["protected_households_from_mora"] > 0
    assert r1["sample_high_risk_households"] <= r1["sample_households"]
    assert 0 <= r1["protected_households_from_mora"] <= r1["projected_high_risk_households"]

    # Zero adoption gives zero CI90 and zero protected households
    r_zero = simulate_el_nino(
        df,
        hourly,
        {
            "preset": "personalizado",
            "adoption_rate": 0.0,
            "peak_shift_pct": 0.25,
            "tariff_increase_pct": 0.15,
        },
        cfg.el_nino,
        payment_model=payment_model,
    )
    assert r_zero["avoided_peak_mw_ci90"] == {"lower": 0.0, "upper": 0.0}
    assert r_zero["saved_gwh_ci90"] == {"lower": 0.0, "upper": 0.0}
    assert r_zero["protected_households_from_mora"] == 0

    # Strict tariff monotonicity: higher tariff never decreases projected_high_risk_households
    risk_counts = [
        simulate_el_nino(
            df,
            hourly,
            {
                "preset": "personalizado",
                "adoption_rate": 0.30,
                "peak_shift_pct": 0.22,
                "tariff_increase_pct": t,
            },
            cfg.el_nino,
            payment_model=payment_model,
        )["projected_high_risk_households"]
        for t in (0.0, 0.10, 0.20, 0.35)
    ]
    assert risk_counts == sorted(risk_counts)

    # Strict relief monotonicity: higher shift never decreases protected_households_from_mora
    prot_counts = [
        simulate_el_nino(
            df,
            hourly,
            {
                "preset": "personalizado",
                "adoption_rate": 0.30,
                "peak_shift_pct": ps,
                "tariff_increase_pct": 0.15,
            },
            cfg.el_nino,
            payment_model=payment_model,
        )["protected_households_from_mora"]
        for ps in (0.0, 0.10, 0.22, 0.38)
    ]
    assert prot_counts == sorted(prot_counts)
    assert prot_counts[-1] > 0


def test_simulate_household_actions_monotonic_and_signed_explainer():
    import json

    household = {
        "household_id": "H15",
        "ice_score": 48.0,
        "segment_label": "Consumo irregular",
        "monthly_kwh": 97.0,
        "peak_kw": 0.35,
        "curva_punta": 45.0,
        "estabilidad": 50.0,
        "carga_base": 52.0,
        "tariff_risk_score": 82.0,
        "tariff_risk_level": "alto",
        "delinquency_probability": 0.85,
        "current_bill_cop": 71408.73,
        "projected_bill_increase_cop": 10711.31,
        "risk_drivers_json": json.dumps(
            [
                {
                    "feature": "_prior_overdue_norm",
                    "label": "Historial de atraso en periodo previo",
                    "contribution": 0.42,
                    "direction": "increases_risk",
                },
                {
                    "feature": "load_factor",
                    "label": "Uniformidad del perfil horario",
                    "contribution": -0.08,
                    "direction": "reduces_risk",
                },
            ],
            ensure_ascii=False,
        ),
    }
    recs = [
        {
            "offer_id": "PREPAGO",
            "title": "Energía prepago",
            "saving_kwh_month": 7.27,
            "saving_cop_month": 5351.8,
            "peak_reduction_kw": 0.028,
        },
        {
            "offer_id": "EPM_A_TU_PUERTA",
            "title": "EPM a tu puerta",
            "saving_kwh_month": 8.73,
            "saving_cop_month": 6426.5,
            "peak_reduction_kw": 0.035,
        },
    ]

    sim_one = simulate_household_actions(household, recs, ["PREPAGO"])
    sim_two = simulate_household_actions(household, recs, ["PREPAGO", "EPM_A_TU_PUERTA"])
    assert sim_two["saving_cop_month"] >= sim_one["saving_cop_month"]
    assert (
        sim_two["projected_delinquency_probability"] <= sim_one["projected_delinquency_probability"]
    )

    exp = build_household_explanation(
        household, recs, question_key="tariff_shock", selected_offer_ids=["PREPAGO"]
    )
    assert "historial de atraso en periodo previo" in exp["explanation"].lower()
    assert "increases_risk" not in exp["explanation"]


def test_tariff_risk_monotonic_anomaly_and_hgb_oof_platt() -> None:
    import numpy as np

    from energiq.analytics.tariff_risk import (
        MONOTONIC_INCREASING_FEATURES,
        _fit_monotonic_hgb,
    )

    assert "anomaly_rate" in MONOTONIC_INCREASING_FEATURES
    assert "volatility_cv" in MONOTONIC_INCREASING_FEATURES

    rng = np.random.default_rng(7)
    X = rng.normal(0.0, 1.0, size=(36, 4))
    y = (X[:, 0] + 0.5 * X[:, 1] > 0.0).astype(np.int64)
    groups = np.repeat(np.arange(6), 6)
    _, hgb_fold = _fit_monotonic_hgb(X, y, [1, 1, 0, 0], groups=groups)
    assert hgb_fold["calibrator_a"] < 0.0
    assert len(hgb_fold["trees"]) > 0


def test_el_nino_creg_101_120_cop_and_no_double_counting() -> None:
    from energiq.analytics.simulation import build_el_nino_scenarios_rows
    from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk

    cfg = EnergiQConfig.load(Path("configs"))
    df, hourly = _mock_portfolio_for_el_nino()
    df = df.with_columns(
        pl.Series("peak_share", [0.35 if i <= 25 else 0.18 for i in range(1, 101)]),
        pl.Series("load_factor", [0.40 if i <= 25 else 0.55 for i in range(1, 101)]),
        pl.Series("night_base_ratio", [0.35] * 100),
        pl.Series("volatility_cv", [0.45 if i <= 25 else 0.22 for i in range(1, 101)]),
        pl.Series("anomaly_rate", [0.02 if i <= 25 else 0.005 for i in range(1, 101)]),
        pl.Series("creg_meta_daily_kwh", [9.0] * 100),
        pl.Series("creg_recent_daily_kwh", [11.5 if i <= 20 else 8.5 for i in range(1, 101)]),
        pl.Series(
            "creg_band", ["recargo_gt_110" if i <= 20 else "neutral_90_110" for i in range(1, 101)]
        ),
        pl.Series("creg_excess_kwh_month", [48.0 if i <= 20 else 0.0 for i in range(1, 101)]),
        pl.Series("creg_surcharge_factor", [1.30] * 100),
        pl.Series("active_unit_cop", [850.0] * 100),
    )
    billing_rows = []
    for i in range(1, 101):
        hid = f"HH_{i:04d}"
        is_mora = i <= 25
        for p in ("2026-08", "2026-09"):
            billing_rows.append(
                {
                    "household_id": hid,
                    "billing_period": p,
                    "bill_amount_cop": 267_000.0,
                    "subsidy_cop": 35_000.0,
                    "payment_status": "en_mora" if is_mora else "al_dia",
                    "days_overdue": 15 if is_mora else 0,
                    "is_matured": True,
                }
            )
    tr_res = evaluate_supervised_tariff_risk(pl.DataFrame(billing_rows), df, tariff_shock_pct=0.0)
    merged = df.drop(
        ["tariff_risk_score", "tariff_risk_level", "current_bill_cop", "days_overdue"]
    ).join(tr_res.scores, on="household_id", how="left")
    base_high_count = int(merged.filter(pl.col("tariff_risk_level") == "alto").height)

    sim_zero_shock = simulate_el_nino(
        merged,
        hourly,
        {
            "preset": "personalizado",
            "adoption_rate": 0.30,
            "peak_shift_pct": 0.20,
            "tariff_increase_pct": 0.0,
        },
        cfg.el_nino,
        payment_model=tr_res.model_artifact,
    )
    assert sim_zero_shock["sample_high_risk_households"] == base_high_count
    assert sim_zero_shock["sample_saved_cop"] > 0.0
    assert sim_zero_shock["cohort_saved_cop"] > sim_zero_shock["sample_saved_cop"]
    assert sim_zero_shock["sample_creg_surcharge_households"] == 20
    assert sim_zero_shock["cohort_creg_surcharge_households"] == 50_000
    assert sim_zero_shock["creg_surcharge_cop_avoided"] > 0.0

    csv_rows = build_el_nino_scenarios_rows(merged, hourly, cfg.el_nino, tr_res.model_artifact)
    header = csv_rows[0]
    assert "cohorte_mw_ci90_inf" in header
    assert "cohorte_cop_ahorrados" in header
    assert "cohorte_recargo_creg_evitado_cop" in header

    exp_ice = build_household_explanation(
        {
            "household_id": "H01",
            "ice_score": 55.0,
            "personal_peak_hour": 8,
            "personal_peak_kw": 1.15,
            "creg_meta_daily_kwh": 9.2,
            "creg_band": "recargo_gt_110",
            "monthly_kwh": 260.0,
        },
        [
            {
                "offer_id": "PREPAGO",
                "title": "Energía prepago",
                "saving_kwh_month": 15.0,
                "saving_cop_month": 12000.0,
                "peak_reduction_kw": 0.1,
                "trigger_signal_label": "Señal: Salud de pago y mora",
                "rule_reason": "Exento de recargo CREG 101 120.",
            }
        ],
        question_key="why_ice",
    )
    assert exp_ice["key_numbers"]["personal_peak_hour"] == 8
    assert "08:00" in exp_ice["explanation"]


def test_simulate_el_nino_zero_rebound_peak_and_yaml_preset_authority() -> None:
    cfg = EnergiQConfig.load(Path("configs"))
    n = 40
    hh_ids = [f"HH_{i:04d}" for i in range(1, n + 1)]
    df = pl.DataFrame(
        {
            "household_id": hh_ids,
            "coverage_status": ["sufficient"] * n,
            "monthly_kwh": [320.0] * n,
            "peak_kw": [1.4] * n,
            "tariff_risk_score": [30.0] * n,
            "tariff_risk_level": ["bajo"] * n,
            "current_bill_cop": [240_000.0] * n,
            "days_overdue": [0] * n,
        }
    )
    hourly_rows = [
        {
            "household_id": hid,
            "hour": h,
            "household_kwh": (
                1.4
                if h in (18, 19, 20)
                else (0.95 if h == 21 else (0.55 if 6 <= h <= 17 else 0.30))
            ),
        }
        for hid in hh_ids
        for h in range(24)
    ]
    hourly = pl.DataFrame(hourly_rows)

    crit = simulate_el_nino(
        df,
        hourly,
        {
            "preset": "ambicioso",
            "adoption_rate": 0.05,
            "peak_shift_pct": 0.05,
            "tariff_increase_pct": 0.01,
            "horizon_months": 6,
        },
        cfg.el_nino,
    )
    curve = crit["hourly_curve"]
    base_max = max(pt["baseline_kw"] for pt in curve)
    flex_max = max(pt["flexible_kw"] for pt in curve)
    assert flex_max <= base_max
    rebound_hours = [pt["hour"] for pt in curve if pt["flexible_kw"] > pt["baseline_kw"]]
    assert rebound_hours
    assert all(6 <= h <= 17 for h in rebound_hours)

    # Preset "ambicioso" must ignore custom slider overrides and match authoritative YAML values
    crit_clean = simulate_el_nino(df, hourly, {"preset": "ambicioso"}, cfg.el_nino)
    assert crit["cohort_avoided_peak_mw"] == crit_clean["cohort_avoided_peak_mw"]
    assert crit["cohort_saved_gwh"] == crit_clean["cohort_saved_gwh"]

    # Preset "personalizado" honors explicit caller overrides
    custom = simulate_el_nino(
        df,
        hourly,
        {
            "preset": "personalizado",
            "adoption_rate": 0.10,
            "peak_shift_pct": 0.10,
            "tariff_increase_pct": 0.05,
            "horizon_months": 6,
        },
        cfg.el_nino,
    )
    assert custom["cohort_avoided_peak_mw"] < crit["cohort_avoided_peak_mw"]
