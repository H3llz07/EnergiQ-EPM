import json
from pathlib import Path

import numpy as np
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
    assert 1 <= len(drivers) <= 4
    assert isinstance(drivers[0], dict)
    assert {"feature", "label", "contribution", "direction"}.issubset(drivers[0].keys())


def test_panel_groupkfold_benchmark_zero_pickle_and_signed_attributions():
    from datetime import datetime, timedelta

    from energiq.analytics.tariff_risk import (
        HIGH_RISK_THRESHOLD_PROB,
        evaluate_supervised_tariff_risk,
        predict_calibrated_probability,
    )

    assert HIGH_RISK_THRESHOLD_PROB == 0.55

    n_hh = 24
    base_dt = datetime(2026, 4, 1, 0, 0, 0)
    ami_rows = []
    hh_rows = []
    billing_rows = []

    for i in range(n_hh):
        hid = f"HH_{i + 1:04d}"
        high_risk = i % 2 == 0
        for h_idx in range(96):
            ts = base_dt + timedelta(days=h_idx * 1)
            hr = h_idx % 24
            kwh = (0.85 if hr in (18, 19, 20) else 0.22) if high_risk else 0.28
            ami_rows.append({"household_id": hid, "timestamp": ts, "active_kwh": kwh})

        hh_rows.append(
            {
                "household_id": hid,
                "coverage_status": "sufficient",
                "monthly_kwh": 260.0 if high_risk else 170.0,
                "peak_share": 0.42 if high_risk else 0.20,
                "load_factor": 0.36 if high_risk else 0.58,
                "night_base_ratio": 0.34,
                "volatility_cv": 0.62 if high_risk else 0.24,
                "anomaly_rate": 0.03 if high_risk else 0.004,
            }
        )
        for m_idx in range(6):
            period = f"2026-{4 + m_idx:02d}-15"
            overdue = (18 + m_idx) if (high_risk and m_idx >= 1) else 0
            billing_rows.append(
                {
                    "household_id": hid,
                    "billing_period": period,
                    "bill_amount_cop": (210_000.0 + m_idx * 12_000.0) if high_risk else 135_000.0,
                    "subsidy_cop": 25_000.0 if high_risk else 5_000.0,
                    "payment_status": "en_mora" if overdue > 5 else "al_dia",
                    "days_overdue": overdue,
                    "is_matured": True,
                }
            )

    ami_lf = pl.DataFrame(ami_rows).lazy()
    hh_df = pl.DataFrame(hh_rows)
    billing_df = pl.DataFrame(billing_rows)

    res = evaluate_supervised_tariff_risk(
        billing_df=billing_df,
        features_df=hh_df,
        ami_lf=ami_lf,
        peak_hours=(18, 19, 20),
    )

    assert res.model_metrics["supervised_model_used"] is True
    assert res.model_metrics["model_mode"] == "panel_oof_groupkfold"
    benchmark = res.model_metrics["model_benchmark"]
    assert len(benchmark) == 2
    assert sum(1 for item in benchmark if item["selected"]) == 1
    assert res.model_artifact["model_benchmark"] == benchmark
    assert res.model_artifact["model_family"] in {"monotonic_logistic", "monotonic_hgb"}
    assert "subsidy_share" in res.scores.columns

    # Pure JSON roundtrip (zero pickle) and monotonic stress check
    reloaded_artifact = json.loads(json.dumps(res.model_artifact))
    feats = reloaded_artifact["feature_names"]
    base_vec = np.zeros((1, len(feats)), dtype=np.float64)
    high_vec = base_vec.copy()
    for col_name in ("_bill_ratio", "_bill_trend", "_prior_overdue_norm", "peak_share"):
        if col_name in feats:
            high_vec[0, feats.index(col_name)] = 1.5
    p_low = float(predict_calibrated_probability(reloaded_artifact, base_vec)[0])
    p_high = float(predict_calibrated_probability(reloaded_artifact, high_vec)[0])
    assert p_high >= p_low

    # Signed local attributions
    score_rows = {r["household_id"]: r for r in res.scores.iter_rows(named=True)}
    drivers = json.loads(score_rows["HH_0001"]["risk_drivers_json"])
    assert len(drivers) >= 1
    assert all(d["direction"] in {"increases_risk", "reduces_risk"} for d in drivers)


def test_pure_layer1_no_synthetic_anom_and_normalized_layer2():
    cfg = EnergiQConfig.load(Path("configs"))
    hh = _sample_households().with_columns(
        pl.Series("reactive_intensity", [0.85, 0.15, 0.0]),
        pl.Series("anomaly_rate", [0.05, 0.0, 0.0]),
    )
    hourly = pl.DataFrame(
        {
            "household_id": ["HH_0001"] * 24 + ["HH_0002"] * 24 + ["HH_0003"] * 24,
            "hour": list(range(24)) * 3,
            "household_kwh": (
                [0.20] * 6
                + [0.30] * 12
                + [0.70, 1.80, 0.70]
                + [0.25] * 3
                + [0.40] * 6
                + [0.50] * 12
                + [0.60] * 3
                + [0.45] * 3
                + [0.0] * 24
            ),
            # HH_0001 has real anomaly at 19h; HH_0002 has zero anomalies despite reactive signal
            "is_anomaly": [h == 19 for h in range(24)] + [False] * 24 + [False] * 24,
        }
    )

    eu_df = estimate_end_uses_two_layers(hh, hourly, cfg.end_use_proxies)
    rows = {r["household_id"]: r for r in eu_df.iter_rows(named=True)}

    # Without anomalous hours, Layer 1 spike/reactive component must be strictly 0.0
    assert rows["HH_0002"]["componente_reactiva_o_picos_pct"] == 0.0
    assert (
        rows["HH_0002"]["carga_base_pct"]
        + rows["HH_0002"]["bloque_diurno_pct"]
        + rows["HH_0002"]["pico_nocturno_pct"]
    ) == pytest.approx(100.0, abs=0.1)

    # With a real anomalous peak hour, spike excess is measured directly and sums to 100.0
    assert rows["HH_0001"]["componente_reactiva_o_picos_pct"] > 0.0
    assert (
        rows["HH_0001"]["carga_base_pct"]
        + rows["HH_0001"]["bloque_diurno_pct"]
        + rows["HH_0001"]["pico_nocturno_pct"]
        + rows["HH_0001"]["componente_reactiva_o_picos_pct"]
    ) == pytest.approx(100.0, abs=0.1)

    # Layer 2 active category midpoints normalized around 100%
    layer2 = json.loads(rows["HH_0001"]["end_use_layer2_json"])
    mid_sum = sum(
        0.5 * (item["min_pct"] + item["max_pct"]) for item in layer2 if item["max_pct"] > 0
    )
    assert 92.0 <= mid_sum <= 108.0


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


def test_tariff_risk_metadata_active_unit_cop_and_mora_cop_at_risk() -> None:
    from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk

    hh = _sample_households().filter(pl.col("coverage_status") == "sufficient")
    billing = _sample_billing().with_columns(
        pl.Series("active_unit_cop", [812.5, 815.0, 790.0, 770.0]),
        pl.Series("billed_kwh", [210.0, 225.0, 370.0, 0.0]),
        pl.Series("is_matured", [True, True, True, True]),
    )
    res = evaluate_supervised_tariff_risk(billing, hh, tariff_shock_pct=0.15)
    assert "days_overdue > 5" in res.model_metrics["target_definition"]
    assert "híbrida" in res.model_metrics["cancelada_policy"].lower()
    assert res.model_metrics["mora_cop_at_risk"] >= 0.0
    rows = {r["household_id"]: r for r in res.scores.iter_rows(named=True)}
    assert rows["HH_0001"]["active_unit_cop"] == pytest.approx(813.75, abs=0.1)
    # Net effective tariff applies the household subsidy ratio: 65,000 / (215,000 + 65,000)
    expected_net_tariff = 813.75 * (215000.0 / (215000.0 + 65000.0))
    assert rows["HH_0001"]["effective_tariff_cop_per_kwh"] == pytest.approx(
        expected_net_tariff, abs=0.5
    )
    assert rows["HH_0001"]["billed_kwh"] == pytest.approx(225.0, abs=0.1)


def test_end_uses_kwh_cop_and_nilm_portfolio_bridge_caveats() -> None:
    cfg = EnergiQConfig.load(Path("configs"))
    valid_nilm_keys = {c.key for c in cfg.end_use_proxies.categories}
    hh = pl.DataFrame(
        {
            "household_id": ["H_SOLAR", "H_PREPAGO", "H_DUCHA"],
            "coverage_status": ["sufficient", "sufficient", "sufficient"],
            "monthly_kwh": [260.0, 210.0, 195.0],
            "bloque_diurno_pct": [42.0, 22.0, 24.0],
            "pico_nocturno_pct": [18.0, 28.0, 26.0],
            "ice_score": [72.0, 48.0, 52.0],
            "curva_punta": [70.0, 45.0, 58.0],
            "carga_base": [70.0, 60.0, 55.0],
            "calidad_electrica": [85.0, 75.0, 72.0],
            "segment": ["eficiente_estable", "pico_nocturno", "consumo_irregular"],
            "tariff_risk_level": ["bajo", "alto", "bajo"],
            "delinquency_probability": [0.10, 0.72, 0.18],
            "days_overdue": [0, 25, 0],
            "short_spike_intensity": [0.10, 0.20, 0.78],
            "reactive_intensity": [0.12, 0.15, 0.22],
            "anomaly_rate": [0.005, 0.015, 0.04],
            "volatility_cv": [0.22, 0.35, 0.55],
            "solar_export_share": [0.0, 0.0, 0.0],
            "creg_band": ["neutral_90_110", "recargo_gt_110", "neutral_90_110"],
            "active_unit_cop": [910.0, 780.0, 820.0],
        }
    )
    hourly = pl.DataFrame(
        {
            "household_id": ["H_SOLAR"] * 24 + ["H_PREPAGO"] * 24 + ["H_DUCHA"] * 24,
            "hour": list(range(24)) * 3,
            "household_kwh": ([0.35] * 24) * 3,
            "is_anomaly": [False] * 72,
        }
    )
    eu_df = estimate_end_uses_two_layers(hh, hourly, cfg.end_use_proxies)
    eu_rows = {r["household_id"]: r for r in eu_df.iter_rows(named=True)}
    assert eu_rows["H_SOLAR"]["carga_base_kwh_month"] > 0.0
    assert eu_rows["H_SOLAR"]["carga_base_cop_month"] > 0.0
    l2_solar = json.loads(eu_rows["H_SOLAR"]["end_use_layer2_json"])
    assert all("estimated_kwh_min" in item and "estimated_kwh_max" in item for item in l2_solar)

    recs_df = generate_recommendations(hh, cfg.offers)
    assert set(recs_df["linked_nilm_signal_key"].to_list()).issubset(valid_nilm_keys)

    solar_rec = recs_df.filter(
        (pl.col("household_id") == "H_SOLAR") & (pl.col("offer_id") == "SOLAR")
    )
    assert solar_rec.height == 1
    assert "vivienda" in solar_rec["rule_reason"][0].lower()

    prepago_rec = recs_df.filter(
        (pl.col("household_id") == "H_PREPAGO") & (pl.col("offer_id") == "PREPAGO")
    )
    assert prepago_rec.height == 1
    assert "creg 101 120" in prepago_rec["rule_reason"][0].lower()

    ducha_recs = recs_df.filter(pl.col("household_id") == "H_DUCHA")
    assert "ducha_picos_cortos" in ducha_recs["linked_nilm_signal_key"].to_list()


def test_layer1_continuous_baseload_preserves_daytime_and_recs_enforce_solar_mutex() -> None:
    cfg = EnergiQConfig.load(Path("configs"))
    hh = (
        _sample_households()
        .head(2)
        .with_columns(
            pl.Series("tariff_risk_score", [75.0, 25.0]),
            pl.Series("tariff_risk_level", ["alto", "bajo"]),
            pl.Series("delinquency_probability", [0.75, 0.12]),
            pl.Series("current_bill_cop", [200_000.0, 260_000.0]),
            pl.Series("solar_export_share", [0.18, 0.22]),
            pl.Series("short_spike_intensity", [0.40, 0.20]),
            pl.Series("reactive_intensity", [0.20, 0.15]),
            pl.Series("night_p10_kwh", [0.18, 0.30]),
            pl.Series("stratum", ["2", "4"]),
        )
    )
    hourly = pl.DataFrame(
        {
            "household_id": ["HH_0001"] * 24 + ["HH_0002"] * 24,
            "hour": list(range(24)) * 2,
            # Daytime (06..17) above continuous 24h floor so bloque_diurno_pct > 0
            "household_kwh": (
                [0.20] * 6
                + [0.28] * 12
                + [0.65] * 4
                + [0.22] * 2
                + [0.35] * 6
                + [0.48] * 12
                + [0.60] * 4
                + [0.35] * 2
            ),
            "is_anomaly": [False] * 48,
        }
    )
    eu_df = estimate_end_uses_two_layers(hh, hourly, cfg.end_use_proxies)
    for r in eu_df.iter_rows(named=True):
        assert r["bloque_diurno_pct"] > 0.0
        total_l1 = (
            r["carga_base_pct"]
            + r["bloque_diurno_pct"]
            + r["pico_nocturno_pct"]
            + r["componente_reactiva_o_picos_pct"]
        )
        assert total_l1 == pytest.approx(100.0, abs=0.1)

    recs_df = generate_recommendations(hh, cfg.offers)
    solar_ids = {"SOLAR", "SOLAR_COMUNITARIA", "SOLAR_BATERIAS"}
    for r_hh in hh.iter_rows(named=True):
        hid = r_hh["household_id"]
        sub = recs_df.filter(pl.col("household_id") == hid)
        chosen_solar = [oid for oid in sub["offer_id"].to_list() if oid in solar_ids]
        assert len(chosen_solar) <= 1
        assert (sub["saving_cop_month"] <= float(r_hh["current_bill_cop"]) * 0.55 + 1e-2).all()
