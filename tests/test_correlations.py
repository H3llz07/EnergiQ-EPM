"""Unit tests for portfolio correlation analysis and executive findings."""

import math
from datetime import datetime

import polars as pl

from energiq.analytics.correlations import (
    CorrelationAuditResult,
    compute_portfolio_correlations,
)


def _sample_households_and_profiles() -> tuple[pl.DataFrame, pl.DataFrame, pl.DataFrame]:
    n = 12
    households = pl.DataFrame(
        {
            "household_id": [f"HH_{i:04d}" for i in range(n)],
            "coverage_status": ["sufficient"] * (n - 1) + ["insufficient"],
            "segment": (["pico_nocturno"] * 5) + (["eficiente_estable"] * 6) + ["sin_cobertura"],
            "segment_label": (["Pico nocturno marcado"] * 5)
            + (["Eficiente estable"] * 6)
            + ["Cobertura insuficiente"],
            "ice_score": [35.0, 40.0, 45.0, 50.0, 55.0, 72.0, 76.0, 80.0, 84.0, 88.0, 92.0, None],
            "tariff_risk_score": [
                78.0,
                72.0,
                68.0,
                60.0,
                55.0,
                32.0,
                28.0,
                25.0,
                22.0,
                19.0,
                16.0,
                0.0,
            ],
            "delinquency_probability": [
                0.72,
                0.65,
                0.58,
                0.50,
                0.44,
                0.18,
                0.14,
                0.12,
                0.09,
                0.07,
                0.05,
                0.0,
            ],
            "days_overdue": [18, 14, 10, 8, 6, 0, 0, 0, 0, 0, 0, 0],
            "monthly_kwh": [
                210.0,
                340.0,
                180.0,
                290.0,
                240.0,
                310.0,
                195.0,
                275.0,
                220.0,
                350.0,
                250.0,
                0.0,
            ],
            "peak_share": [
                0.42,
                0.39,
                0.36,
                0.33,
                0.30,
                0.22,
                0.20,
                0.18,
                0.16,
                0.14,
                0.12,
                0.0,
            ],
            "volatility_cv": [
                0.48,
                0.44,
                0.40,
                0.35,
                0.32,
                0.20,
                0.18,
                0.16,
                0.14,
                0.12,
                0.10,
                0.0,
            ],
            "carga_base_pct": [
                18.0,
                20.0,
                22.0,
                24.0,
                25.0,
                32.0,
                34.0,
                36.0,
                38.0,
                40.0,
                42.0,
                0.0,
            ],
            "componente_reactiva_o_picos_pct": [
                14.0,
                12.0,
                10.0,
                9.0,
                8.0,
                4.0,
                3.5,
                3.0,
                2.5,
                2.0,
                1.5,
                0.0,
            ],
            "coherence_score": [
                0.68,
                0.71,
                0.74,
                0.77,
                0.80,
                0.85,
                0.87,
                0.89,
                0.91,
                0.93,
                0.95,
                0.0,
            ],
        }
    )

    profile_rows = []
    for i in range(n - 1):
        hh_id = f"HH_{i:04d}"
        for hour in range(24):
            val = 0.85 if hour in (18, 19, 20) else 0.25
            profile_rows.append({"household_id": hh_id, "hour": hour, "household_kwh": val})
    hourly_profiles = pl.DataFrame(profile_rows)

    notifications = pl.DataFrame(
        {
            "household_id": [
                "HH_0000",
                "HH_0000",
                "HH_0000",
                "HH_0001",
                "HH_0001",
                "HH_0002",
                "HH_0003",
            ],
            "sent_at": [datetime(2026, 10, 1, 18, 0)] * 7,
        }
    )
    return households, hourly_profiles, notifications


def test_compute_portfolio_correlations_covers_all_axes_and_excludes_insufficient() -> None:
    households, profiles, notifications = _sample_households_and_profiles()

    res = compute_portfolio_correlations(
        households_df=households,
        hourly_profiles_df=profiles,
        notifications_df=notifications,
        peak_hours=(18, 19, 20),
    )
    assert isinstance(res, CorrelationAuditResult)
    assert len(res.correlations) >= 6
    assert len(res.key_findings) == 3

    keys = {c["key"] for c in res.correlations}
    assert {
        "peak_vs_ice",
        "size_invariance_kwh_vs_ice",
        "mora_vs_peak",
        "ice_vs_tariff_risk_separation",
        "nilm_base_vs_coherence",
        "nilm_spikes_vs_volatility",
        "notifications_vs_mora",
    }.issubset(keys)

    for item in res.correlations:
        assert -1.0 <= item["coefficient"] <= 1.0
        assert not math.isnan(item["coefficient"])
        assert item["sample_size"] == 11  # HH_0011 (insufficient) must be excluded
        assert item["headline"].strip() != ""
        assert item["interpretation"].strip() != ""
        assert item["strength"] in {"fuerte", "moderada", "debil", "nula"}
        assert item["direction"] in {"positiva", "negativa", "neutra"}

    peak_corr = next(c for c in res.correlations if c["key"] == "peak_vs_ice")
    assert peak_corr["coefficient"] < -0.8
    assert peak_corr["strength"] == "fuerte"
    assert peak_corr["direction"] == "negativa"

    notif_corr = next(c for c in res.correlations if c["key"] == "notifications_vs_mora")
    assert notif_corr["coefficient"] > 0.7
    assert notif_corr["category"] == "notificaciones"

    # Deterministic across repeated runs
    res2 = compute_portfolio_correlations(
        households_df=households,
        hourly_profiles_df=profiles,
        notifications_df=notifications,
        peak_hours=(18, 19, 20),
    )
    assert res == res2


def test_compute_portfolio_correlations_handles_missing_notifications_and_constant_columns() -> (
    None
):
    households, profiles, _ = _sample_households_and_profiles()
    const_df = households.with_columns(pl.lit(10.0).alias("volatility_cv"))

    res = compute_portfolio_correlations(
        households_df=const_df,
        hourly_profiles_df=profiles,
        notifications_df=None,
    )
    assert len(res.correlations) >= 6
    for item in res.correlations:
        assert not math.isnan(item["coefficient"])

    spikes_corr = next(c for c in res.correlations if c["key"] == "nilm_spikes_vs_volatility")
    assert spikes_corr["coefficient"] == 0.0
    assert spikes_corr["p_value"] is None
    assert spikes_corr["strength"] == "nula"

    # notifications_vs_mora must be omitted completely when notifications_df is None
    assert "notifications_vs_mora" not in {c["key"] for c in res.correlations}

    # key_findings must include concrete kWh and COP economic/energy magnitude
    all_details = " ".join(f"{f['headline']} {f['detail']}" for f in res.key_findings)
    assert "kWh" in all_details
    assert "COP" in all_details


def test_compute_portfolio_correlations_handles_small_sample_gracefully() -> None:
    households, profiles, notifications = _sample_households_and_profiles()
    tiny_hh = households.head(3)
    res = compute_portfolio_correlations(
        households_df=tiny_hh,
        hourly_profiles_df=profiles.filter(pl.col("household_id").is_in(["HH_0000", "HH_0001"])),
        notifications_df=notifications,
    )
    assert res.correlations == []
    assert res.key_findings == []


def test_compute_portfolio_correlations_bh_fdr_and_structural_note() -> None:
    households, profiles, notifications = _sample_households_and_profiles()
    res = compute_portfolio_correlations(
        households_df=households,
        hourly_profiles_df=profiles,
        notifications_df=notifications,
        peak_hours=(18, 19, 20),
    )

    with_p = [c for c in res.correlations if c["p_value"] is not None]
    assert len(with_p) >= 6
    for item in with_p:
        assert item["q_value"] is not None
        assert item["p_value"] <= item["q_value"] <= 1.0

    peak_corr = next(c for c in res.correlations if c["key"] == "peak_vs_ice")
    assert (
        "estructural" in peak_corr["interpretation"].lower() or "35%" in peak_corr["interpretation"]
    )

    # Non-significant axis must not overclaim independence when |rho| >= 0.25
    size_corr = next(c for c in res.correlations if c["key"] == "size_invariance_kwh_vs_ice")
    if size_corr["p_value"] is not None and size_corr["p_value"] >= 0.05:
        if abs(size_corr["coefficient"]) < 0.25:
            assert "independiente" in size_corr["headline"].lower()
        else:
            assert "no concluyente" in size_corr["headline"].lower()
            assert "independiente" not in size_corr["headline"].lower()


def test_correlations_fdr_prevents_overclaiming_and_rejects_false_independence() -> None:
    # Construct n=10 cohort where monthly_kwh correlates moderately with ice_score (p > 0.05)
    # and peak_share has nominal p < 0.05 that does not survive BH-FDR or signals trend
    hh = pl.DataFrame(
        {
            "household_id": [f"H{i:02d}" for i in range(10)],
            "coverage_status": ["sufficient"] * 10,
            "segment": ["eficiente_estable"] * 5 + ["pico_nocturno"] * 5,
            "segment_label": ["Eficiente estable"] * 5 + ["Pico nocturno marcado"] * 5,
            "monthly_kwh": [100.0, 140.0, 120.0, 190.0, 160.0, 210.0, 180.0, 240.0, 220.0, 260.0],
            "ice_score": [30.0, 55.0, 40.0, 48.0, 62.0, 52.0, 70.0, 65.0, 78.0, 60.0],
            "peak_share": [0.28, 0.22, 0.25, 0.24, 0.19, 0.21, 0.17, 0.18, 0.14, 0.20],
            "tariff_risk_score": [50.0, 40.0, 55.0, 35.0, 60.0, 30.0, 45.0, 65.0, 32.0, 58.0],
            "delinquency_probability": [0.4, 0.3, 0.5, 0.25, 0.6, 0.2, 0.35, 0.7, 0.22, 0.55],
            "carga_base_pct": [35.0, 40.0, 38.0, 42.0, 39.0, 41.0, 44.0, 37.0, 46.0, 40.0],
            "coherence_score": [0.80, 0.85, 0.81, 0.83, 0.84, 0.86, 0.82, 0.79, 0.88, 0.83],
            "componente_reactiva_o_picos_pct": [5.0, 4.0, 6.0, 3.0, 5.5, 2.5, 4.2, 7.0, 2.0, 4.8],
            "volatility_cv": [0.22, 0.19, 0.24, 0.18, 0.21, 0.17, 0.20, 0.26, 0.16, 0.22],
        }
    )
    hp = pl.DataFrame(
        {
            "household_id": ["H00"] * 24,
            "hour": list(range(24)),
            "household_kwh": [0.2 if h not in (18, 19, 20) else 0.5 for h in range(24)],
        }
    )
    res = compute_portfolio_correlations(hh, hp, notifications_df=None, peak_hours=(18, 19, 20))
    size_corr = next(c for c in res.correlations if c["key"] == "size_invariance_kwh_vs_ice")
    assert abs(size_corr["coefficient"]) >= 0.25
    assert "independiente del tamaño" not in size_corr["headline"].lower()

    peak_corr = next(c for c in res.correlations if c["key"] == "peak_vs_ice")
    if peak_corr["p_value"] is not None and peak_corr["p_value"] < 0.05:
        if peak_corr["q_value"] is not None and peak_corr["q_value"] >= 0.10:
            assert "pruebas múltiples" in peak_corr["interpretation"].lower()
