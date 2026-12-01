import json
from pathlib import Path

import polars as pl
import pytest

from energiq.analytics.end_uses import estimate_end_uses_two_layers
from energiq.analytics.recommendations import generate_recommendations
from energiq.analytics.tariff_risk import compute_tariff_risk
from energiq.config import EnergiQConfig


def _sample_households() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0002", "HH_0003"],
            "coverage_status": ["sufficient", "sufficient", "insufficient"],
            "monthly_kwh": [220.0, 380.0, 0.0],
            "peak_share": [0.42, 0.18, 0.0],
            "load_factor": [0.38, 0.55, 0.0],
            "night_base_ratio": [0.35, 0.82, 0.0],
            "volatility_cv": [0.55, 0.30, 0.0],
            "anomaly_rate": [0.02, 0.005, 0.0],
            "ice_score": [52.0, 68.0, 0.0],
            "curva_punta": [38.0, 74.0, 0.0],
            "estabilidad": [62.0, 82.0, 0.0],
            "carga_base": [72.0, 32.0, 0.0],
            "calidad_electrica": [45.0, 88.0, None],
            "segment": ["pico_nocturno", "carga_base_elevada", "sin_cobertura"],
        }
    )


def _sample_billing() -> pl.DataFrame:
    return pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0001", "HH_0002", "HH_0003"],
            "billing_period": ["2026-09", "2026-10", "2026-10", "2026-10"],
            "bill_amount_cop": [190000.0, 215000.0, 295000.0, 0.0],
            "tariff_code": ["RES_E2", "RES_E2", "RES_E4", "RES_E1"],
            "subsidy_cop": [65000.0, 65000.0, 0.0, 0.0],
            "payment_status": ["en_mora", "en_mora", "al_dia", "al_dia"],
            "days_overdue": [18, 22, 0, 0],
        }
    )


def test_compute_tariff_risk_stays_separate_from_ice():
    hh = _sample_households()
    billing = _sample_billing()
    risk_df = compute_tariff_risk(billing, hh, tariff_shock_pct=0.15)

    assert risk_df.height == 3
    assert "ice_score" not in risk_df.columns
    rows = {r["household_id"]: r for r in risk_df.iter_rows(named=True)}
    assert rows["HH_0001"]["tariff_risk_score"] > rows["HH_0002"]["tariff_risk_score"]
    assert rows["HH_0001"]["tariff_risk_level"] in {"medio", "alto"}
    assert rows["HH_0001"]["projected_bill_increase_cop"] == pytest.approx(
        215000.0 * 0.15, rel=1e-4
    )
    assert rows["HH_0003"]["tariff_risk_level"] == "bajo"


def test_estimate_end_uses_two_layers_sum_and_orientative_ranges():
    cfg = EnergiQConfig.load(Path("configs"))
    hh = _sample_households()
    hourly = pl.DataFrame(
        {
            "household_id": ["HH_0001"] * 24 + ["HH_0002"] * 24 + ["HH_0003"] * 24,
            "hour": list(range(24)) * 3,
            "household_kwh": (
                [0.18] * 6
                + [0.25] * 12
                + [0.65] * 3
                + [0.22] * 3
                + [0.48] * 6
                + [0.52] * 12
                + [0.58] * 3
                + [0.46] * 3
                + [0.0] * 24
            ),
            "is_anomaly": [False] * 72,
        }
    )

    eu_df = estimate_end_uses_two_layers(hh, hourly, cfg.end_use_proxies)
    rows = {r["household_id"]: r for r in eu_df.iter_rows(named=True)}

    for hid in ("HH_0001", "HH_0002"):
        r = rows[hid]
        total_l1 = (
            r["carga_base_pct"]
            + r["bloque_diurno_pct"]
            + r["pico_nocturno_pct"]
            + r["componente_reactiva_o_picos_pct"]
        )
        assert total_l1 == pytest.approx(100.0, abs=0.1)
        layer2 = json.loads(r["end_use_layer2_json"])
        assert len(layer2) == len(cfg.end_use_proxies.categories)
        for item in layer2:
            assert item["is_orientative_proxy"] is True
            assert 0 <= item["min_pct"] <= item["max_pct"] <= 100

    assert rows["HH_0003"]["carga_base_pct"] == 0.0


def test_supervised_tariff_risk_calibration_and_human_drivers():
    from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk

    n = 36
    hh = pl.DataFrame(
        {
            "household_id": [f"HH_{i:04d}" for i in range(1, n + 1)],
            "coverage_status": ["sufficient"] * n,
            "monthly_kwh": [180.0 + (i % 6) * 45.0 for i in range(n)],
            "peak_share": [0.44 if i % 3 == 0 else 0.22 for i in range(n)],
            "load_factor": [0.35 if i % 3 == 0 else 0.56 for i in range(n)],
            "night_base_ratio": [0.40 + 0.03 * (i % 5) for i in range(n)],
            "volatility_cv": [0.68 if i % 3 == 0 else 0.25 for i in range(n)],
            "anomaly_rate": [0.03 if i % 3 == 0 else 0.004 for i in range(n)],
            "stratum": [2 if i % 3 == 0 else 4 for i in range(n)],
        }
    )
    billing_rows = []
    for i in range(n):
        hid = f"HH_{i + 1:04d}"
        high_risk = i % 3 == 0
        for period_idx, period in enumerate(("2026-09", "2026-10")):
            overdue = (14 if period_idx == 1 else 10) if high_risk else 0
            billing_rows.append(
                {
                    "household_id": hid,
                    "billing_period": period,
                    "bill_amount_cop": 240000.0 if high_risk else 175000.0,
                    "tariff_code": "RES_E2" if high_risk else "RES_E4",
                    "subsidy_cop": 60000.0 if high_risk else 0.0,
                    "payment_status": "en_mora" if overdue > 5 else "al_dia",
                    "days_overdue": overdue,
                }
            )
    billing = pl.DataFrame(billing_rows)

    res = evaluate_supervised_tariff_risk(billing, hh, tariff_shock_pct=0.15)
    assert res.model_metrics["supervised_model_used"] is True
    assert res.model_metrics["roc_auc"] >= 0.70
    assert 0.0 <= res.model_metrics["brier_score"] <= 0.35

    rows = {r["household_id"]: r for r in res.scores.iter_rows(named=True)}
    assert 0.0 <= rows["HH_0001"]["delinquency_probability"] <= 1.0
    assert rows["HH_0001"]["delinquency_probability"] > rows["HH_0002"]["delinquency_probability"]
    drivers = json.loads(rows["HH_0001"]["risk_drivers_json"])
    assert 1 <= len(drivers) <= 3


def test_five_nilm_signals_coherence_and_max_three_recommendations():
    cfg = EnergiQConfig.load(Path("configs"))
    hh = _sample_households().with_columns(
        pl.Series("tariff_risk_score", [78.0, 28.0, 5.0]),
        pl.Series("tariff_risk_level", ["alto", "bajo", "bajo"]),
        pl.Series("delinquency_probability", [0.76, 0.14, 0.02]),
        pl.Series("current_bill_cop", [215000.0, 295000.0, 0.0]),
        pl.Series("solar_export_share", [0.0, 0.12, 0.0]),
        pl.Series("short_spike_intensity", [0.65, 0.15, 0.0]),
        pl.Series("reactive_intensity", [0.42, 0.18, 0.0]),
    )
    hourly = pl.DataFrame(
        {
            "household_id": ["HH_0001"] * 24 + ["HH_0002"] * 24 + ["HH_0003"] * 24,
            "hour": list(range(24)) * 3,
            "household_kwh": (
                [0.18] * 6
                + [0.25] * 12
                + [0.65] * 3
                + [0.22] * 3
                + [0.48] * 6
                + [0.52] * 12
                + [0.58] * 3
                + [0.46] * 3
                + [0.0] * 24
            ),
            "is_anomaly": [False] * 72,
        }
    )

    eu_df = estimate_end_uses_two_layers(hh, hourly, cfg.end_use_proxies)
    eu_rows = {r["household_id"]: r for r in eu_df.iter_rows(named=True)}
    assert 0.0 <= eu_rows["HH_0001"]["coherence_score"] <= 1.0
    assert eu_rows["HH_0001"]["coherence_score"] > 0.4
    layer2 = json.loads(eu_rows["HH_0001"]["end_use_layer2_json"])
    assert len(layer2) == 5
    for item in layer2:
        assert "estimated_cop_min" in item
        assert "estimated_cop_max" in item
        assert "signal_status" in item

    recs_df = generate_recommendations(hh, cfg.offers)
    for hid in ("HH_0001", "HH_0002"):
        sub = recs_df.filter(pl.col("household_id") == hid)
        assert 1 <= sub.height <= 3
        assert (sub["trigger_signal"].str.len_chars() > 0).all()
        assert (sub["projected_ice_delta"] >= 0.0).all()


def test_generate_recommendations_quantifies_kwh_and_cop():
    cfg = EnergiQConfig.load(Path("configs"))
    hh = _sample_households().with_columns(
        pl.Series("tariff_risk_score", [72.0, 28.0, 5.0]),
        pl.Series("tariff_risk_level", ["alto", "bajo", "bajo"]),
    )
    recs_df = generate_recommendations(hh, cfg.offers)

    assert recs_df.height >= 4
    hh1_offers = recs_df.filter(pl.col("household_id") == "HH_0001")
    assert hh1_offers.height >= 2
    assert (hh1_offers["saving_kwh_month"] > 0).all()
    assert (hh1_offers["saving_cop_month"] > 0).all()
    assert recs_df.filter(pl.col("household_id") == "HH_0003").height == 0
