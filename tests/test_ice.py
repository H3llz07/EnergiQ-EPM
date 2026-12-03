import numpy as np
import polars as pl
import pytest

from energiq.analytics.ice import BASE_ICE_WEIGHTS, _peer_score, compute_ice_scores


def _sample_features(with_quality: bool = True) -> pl.DataFrame:
    rows: list[dict[str, object]] = []
    for i in range(24):
        frac = i / 23.0
        rows.append(
            {
                "household_id": f"HH_{i + 1:04d}",
                "hours_observed": 240,
                "days_observed": 10,
                "coverage_status": "sufficient",
                "total_kwh": 120.0 + i * 10.0,
                "monthly_kwh": 360.0 + i * 30.0,
                "peak_share": 0.14 + frac * 0.28,
                "load_factor": 0.65 - frac * 0.30,
                "night_base_ratio": 0.25 + ((i % 6) / 5.0) * 0.55,
                "volatility_cv": 0.20 + ((i % 5) / 4.0) * 0.65,
                "anomaly_count": i % 4,
                "anomaly_rate": (i % 4) / 240.0,
                "power_factor_mean": (0.97 - frac * 0.12) if with_quality else None,
                "voltage_deviation_pct": (0.8 + frac * 3.5) if with_quality else None,
            }
        )
    # Add 1 insufficient household
    rows.append(
        {
            "household_id": "HH_INSUFF",
            "hours_observed": 24,
            "days_observed": 1,
            "coverage_status": "insufficient",
            "total_kwh": 0.0,
            "monthly_kwh": 0.0,
            "peak_share": 0.0,
            "load_factor": 0.0,
            "night_base_ratio": 0.0,
            "volatility_cv": 0.0,
            "anomaly_count": 0,
            "anomaly_rate": 0.0,
            "power_factor_mean": None,
            "voltage_deviation_pct": None,
        }
    )
    return pl.DataFrame(rows)


def test_ice_ranges_weights_and_spearman_sensitivity() -> None:
    feats = _sample_features(with_quality=True)
    result = compute_ice_scores(feats)

    assert result.has_power_quality is True
    assert result.active_subindices == list(BASE_ICE_WEIGHTS.keys())
    assert sum(result.active_weights.values()) == pytest.approx(1.0, abs=1e-9)

    sufficient = result.scores.filter(pl.col("coverage_status") == "sufficient")
    assert sufficient["ice_score"].min() >= 0.0
    assert sufficient["ice_score"].max() <= 100.0
    for col in ("curva_punta", "estabilidad", "carga_base", "calidad_electrica"):
        assert sufficient[col].min() >= 0.0
        assert sufficient[col].max() <= 100.0
        assert sufficient[col].is_nan().sum() == 0

    assert len(result.sensitivity) == 3
    base_row = result.sensitivity[0]
    assert base_row["spearman_rho"] == pytest.approx(1.0, abs=1e-6)
    assert base_row["mean_rank_shift"] == pytest.approx(0.0, abs=1e-6)
    assert base_row["top_20_agreement"] == pytest.approx(1.0, abs=1e-6)
    for row in result.sensitivity:
        assert -1.0 <= row["spearman_rho"] <= 1.0
        assert 0.0 <= row["top_20_agreement"] <= 1.0


def test_ice_disables_power_quality_and_renormalizes_weights() -> None:
    feats = _sample_features(with_quality=False)
    result = compute_ice_scores(feats)

    assert result.has_power_quality is False
    assert result.active_subindices == ["curva_punta", "estabilidad", "carga_base"]
    assert "calidad_electrica" not in result.active_weights
    assert sum(result.active_weights.values()) == pytest.approx(1.0, abs=1e-9)
    assert result.active_weights["curva_punta"] == pytest.approx(0.35 / 0.85, abs=1e-6)
    assert result.scores["calidad_electrica"].is_null().all()


def test_ice_is_strictly_size_invariant() -> None:
    feats = _sample_features(with_quality=True)
    scaled = feats.with_columns(
        (pl.col("total_kwh") * 3.0).alias("total_kwh"),
        (pl.col("monthly_kwh") * 3.0).alias("monthly_kwh"),
    )

    res_a = compute_ice_scores(feats).scores.sort("household_id")
    res_b = compute_ice_scores(scaled).scores.sort("household_id")

    insuff_a = res_a.filter(pl.col("coverage_status") != "sufficient")
    assert insuff_a["ice_score"].is_null().all()

    suff_a = res_a.filter(pl.col("coverage_status") == "sufficient")["ice_score"].to_list()
    suff_b = res_b.filter(pl.col("coverage_status") == "sufficient")["ice_score"].to_list()
    assert suff_a == pytest.approx(suff_b, abs=1e-6)


def test_ice_top_20_agreement_and_assumptions_on_n22() -> None:
    feats = _sample_features(with_quality=True).head(22)
    res = compute_ice_scores(feats, min_peer_group_size=15)

    assert res.peer_stratification_used is False
    assert isinstance(res.assumptions, list)
    assert any("cohorte global" in msg.lower() for msg in res.assumptions)
    assert any("monthly_kwh" in msg for msg in res.assumptions)
    # 20% of 22 = 4.4 -> 4; even if 1 of top 4 shifts, agreement is 0.75 (not 5-based 0.80)
    for row in res.sensitivity:
        assert row["top_20_agreement"] * 4 == pytest.approx(
            round(row["top_20_agreement"] * 4), abs=1e-6
        )


def test_ice_peer_score_smooths_tails_without_literal_zero_or_hundred() -> None:
    feats = _sample_features(with_quality=True).head(22)
    res = compute_ice_scores(feats, min_peer_group_size=15)
    suff = res.scores.filter(pl.col("coverage_status") == "sufficient")

    for col in ("curva_punta", "estabilidad", "carga_base", "calidad_electrica", "ice_score"):
        assert float(suff[col].min()) >= 2.0
        assert float(suff[col].max()) <= 98.0
        assert float(suff[col].min()) > 0.0
        assert float(suff[col].max()) < 100.0

    # Strict monotonicity across core and compressed tails (even extreme outliers stay ordered)
    raw = np.array([0.05, 0.10, 0.20, 0.30, 0.40, 0.50, 0.60, 0.70, 0.80, 0.90, 1.50, 5.00])
    asc = _peer_score(raw, higher_is_better=True)
    desc = _peer_score(raw, higher_is_better=False)
    assert np.all(np.diff(asc) > 0.0)
    assert np.all(np.diff(desc) < 0.0)
    assert float(asc.min()) >= 2.0 and float(asc.max()) <= 98.0
    assert float(desc.min()) >= 2.0 and float(desc.max()) <= 98.0
    assert any("suavizado" in msg.lower() for msg in res.assumptions)


def test_ice_24h_curva_punta_recalibration_and_missing_stratum_assumption() -> None:
    base = _sample_features(with_quality=True).head(22)
    with_24h = base.with_columns((0.18 + (pl.col("peak_share") * 0.5)).alias("personal_peak_share"))
    res_a = compute_ice_scores(with_24h, min_peer_group_size=15)

    assert res_a.peer_stratification_used is False
    assert any("protección de datos" in msg.lower() for msg in res_a.assumptions)
    assert any("cohorte global" in msg.lower() for msg in res_a.assumptions)
    assert not any("< min_peer_group_size" in msg for msg in res_a.assumptions)
    assert all(row["spearman_rho"] >= 0.85 for row in res_a.sensitivity)

    # Shifting personal_peak_share must affect curva_punta cleanly
    shifted = with_24h.with_columns(
        (1.0 - pl.col("personal_peak_share")).alias("personal_peak_share")
    )
    res_b = compute_ice_scores(shifted, min_peer_group_size=15)
    assert res_a.scores["curva_punta"].to_list() != res_b.scores["curva_punta"].to_list()

    # When stratum IS present but groups are < min_peer_group_size, mention min_peer_group_size
    with_small_strata = with_24h.with_columns(
        (pl.int_range(pl.len()) % 3 + 1).cast(pl.String).alias("stratum")
    )
    res_strata = compute_ice_scores(with_small_strata, min_peer_group_size=15)
    assert any("min_peer_group_size=15" in msg for msg in res_strata.assumptions)
    assert not any("N=22 < min_peer_group_size" in msg for msg in res_strata.assumptions)


def test_ice_annotates_solar_prosumer_peer_group() -> None:
    feats = (
        _sample_features(with_quality=True)
        .head(22)
        .with_columns(
            pl.when(pl.col("household_id") == "HH_0001")
            .then(0.35)
            .otherwise(0.0)
            .alias("solar_export_share")
        )
    )
    res = compute_ice_scores(feats, min_peer_group_size=15)
    rows = {r["household_id"]: r for r in res.scores.iter_rows(named=True)}
    assert "Prosumidor solar" in str(rows["HH_0001"]["peer_group"])
    assert "Prosumidor solar" not in str(rows["HH_0002"]["peer_group"])
    assert any("bidireccional" in msg.lower() for msg in res.assumptions)
