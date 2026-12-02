import polars as pl
import pytest

from energiq.analytics.ice import compute_ice_scores
from energiq.analytics.segmentation import CANONICAL_SEGMENT_LABELS, segment_households


def _build_archetype_cohort() -> tuple[pl.DataFrame, pl.DataFrame]:
    feat_rows: list[dict[str, object]] = []
    hourly_rows: list[dict[str, object]] = []

    archetypes = [
        # Efficient balanced
        ("EF", 0.14, 0.72, 0.25, 0.18, 0.002),
        # Strong evening peak
        ("PK", 0.42, 0.35, 0.22, 0.45, 0.004),
        # High night base load
        ("NB", 0.18, 0.65, 0.85, 0.22, 0.003),
        # Irregular volatile consumption
        ("IR", 0.25, 0.40, 0.40, 0.92, 0.045),
    ]

    for prefix, peak_s, lf, night_b, vol, anom in archetypes:
        for i in range(8):
            hh_id = f"HH_{prefix}_{i:02d}"
            jitter = (i - 3.5) * 0.005
            feat_rows.append(
                {
                    "household_id": hh_id,
                    "hours_observed": 240,
                    "days_observed": 10,
                    "coverage_status": "sufficient",
                    "total_kwh": 150.0 + i * 5.0,
                    "monthly_kwh": 450.0 + i * 15.0,
                    "peak_share": max(0.05, peak_s + jitter),
                    "load_factor": min(0.95, max(0.1, lf - jitter)),
                    "night_base_ratio": max(0.05, night_b + jitter),
                    "volatility_cv": max(0.05, vol + jitter),
                    "anomaly_count": int(anom * 240),
                    "anomaly_rate": max(0.0, anom + jitter * 0.1),
                    "power_factor_mean": 0.94,
                    "voltage_deviation_pct": 1.2,
                }
            )
            curve = []
            for h in range(24):
                if 0 <= h <= 5:
                    val = night_b
                elif 18 <= h <= 20:
                    val = peak_s * 3.0
                else:
                    val = 0.45 + (0.25 if (prefix == "IR" and h % 3 == 0) else 0.0)
                curve.append(val)
            total = sum(curve)
            for h, val in enumerate(curve):
                hourly_rows.append(
                    {
                        "household_id": hh_id,
                        "hour": h,
                        "household_kwh": val,
                        "normalized_share": val / total,
                        "is_anomaly": False,
                    }
                )

    # Add 1 insufficient household
    feat_rows.append(
        {
            "household_id": "HH_SHORT",
            "hours_observed": 12,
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
    for h in range(24):
        hourly_rows.append(
            {
                "household_id": "HH_SHORT",
                "hour": h,
                "household_kwh": 0.0,
                "normalized_share": 0.0,
                "is_anomaly": False,
            }
        )

    return pl.DataFrame(feat_rows), pl.DataFrame(hourly_rows)


def test_segmentation_reproducible_silhouette_and_canonical_labels() -> None:
    feats, hourly = _build_archetype_cohort()
    ice_res = compute_ice_scores(feats)

    seg_1 = segment_households(ice_res.scores, hourly, n_clusters=4)
    seg_2 = segment_households(ice_res.scores, hourly, n_clusters=4)

    assert seg_1.assignments.sort("household_id")["segment"].to_list() == (
        seg_2.assignments.sort("household_id")["segment"].to_list()
    )
    assert seg_1.global_silhouette > 0.3
    assert seg_1.stability_ari > 0.85

    suff = seg_1.assignments.filter(pl.col("coverage_status") == "sufficient")
    assert set(suff["segment"].unique().to_list()).issubset(set(CANONICAL_SEGMENT_LABELS.keys()))
    assert suff["segment"].n_unique() == 4

    insuff = seg_1.assignments.filter(pl.col("household_id") == "HH_SHORT").row(0, named=True)
    assert insuff["segment"] == "sin_cobertura"
    assert insuff["segment_label"] == "Cobertura insuficiente"

    assert len(seg_1.silhouette_rows) == 4
    assert seg_1.active_k == 4
    assert sum(row["count"] for row in seg_1.silhouette_rows) == 32
    assert "segment_avg_kwh" in seg_1.hourly_profiles.columns
    assert seg_1.hourly_profiles["segment_avg_kwh"].is_null().sum() == 0
    assert seg_1.global_silhouette == pytest.approx(seg_2.global_silhouette, abs=1e-6)


def test_segmentation_avoids_singletons_on_small_cohort_n22() -> None:
    feats_full, hourly_full = _build_archetype_cohort()
    # Take 22 sufficient households across archetypes (6+6+6+4) to mirror EPM cohort size
    keep_ids = (
        [f"HH_EF_{i:02d}" for i in range(6)]
        + [f"HH_PK_{i:02d}" for i in range(6)]
        + [f"HH_NB_{i:02d}" for i in range(6)]
        + [f"HH_IR_{i:02d}" for i in range(4)]
    )
    feats = feats_full.filter(pl.col("household_id").is_in(keep_ids))
    hourly = hourly_full.filter(pl.col("household_id").is_in(keep_ids))
    ice_res = compute_ice_scores(feats)

    seg = segment_households(ice_res.scores, hourly, n_clusters=4)
    assert len(seg.silhouette_rows) in (3, 4)
    assert seg.active_k == len(seg.silhouette_rows)
    assert all(row["count"] >= 3 for row in seg.silhouette_rows)


def test_segmentation_6d_feature_matrix_with_24h_metrics() -> None:
    from energiq.analytics.segmentation import _build_feature_matrix

    feats, hourly = _build_archetype_cohort()
    ice_res = compute_ice_scores(feats)
    suff = ice_res.scores.filter(pl.col("coverage_status") == "sufficient")
    mat = _build_feature_matrix(suff, hourly)
    assert mat.shape == (32, 6)
