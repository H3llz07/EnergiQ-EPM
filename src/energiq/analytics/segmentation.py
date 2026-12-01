"""Hybrid K-Means behavioral segmentation with balanced feature weighting and guardrails."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
from sklearn.metrics import adjusted_rand_score, silhouette_samples, silhouette_score
from sklearn.preprocessing import StandardScaler

CANONICAL_SEGMENT_LABELS: dict[str, str] = {
    "eficiente_estable": "Eficiente estable",
    "pico_nocturno": "Pico nocturno marcado",
    "carga_base_elevada": "Carga base elevada",
    "consumo_irregular": "Consumo irregular",
}

INSUFFICIENT_SEGMENT = "sin_cobertura"
INSUFFICIENT_SEGMENT_LABEL = "Cobertura insuficiente"
STABILITY_SEEDS = (42, 7, 13, 99)


@dataclass(frozen=True)
class SegmentationResult:
    assignments: pl.DataFrame
    hourly_profiles: pl.DataFrame
    global_silhouette: float
    stability_ari: float
    silhouette_rows: list[dict[str, Any]]
    silhouette_sweep: dict[str, float] = field(default_factory=dict)


def _rule_based_segment(
    peak_share: float,
    night_base_ratio: float,
    volatility_cv: float,
    anomaly_rate: float,
) -> str:
    """Interpretable deterministic fallback when cohort size < 4 or guardrail overrides."""
    if volatility_cv >= 0.65 or anomaly_rate >= 0.02:
        return "consumo_irregular"
    if peak_share >= 0.35:
        return "pico_nocturno"
    if night_base_ratio >= 0.60:
        return "carga_base_elevada"
    return "eficiente_estable"


def _map_clusters_to_segments(
    suff_df: pl.DataFrame,
    raw_labels: np.ndarray,
) -> dict[int, str]:
    """Deterministically map K-Means cluster IDs to interpretable behavioral segment keys."""
    df_with_cluster = suff_df.with_columns(pl.Series("_cluster", raw_labels.tolist()))
    summary = (
        df_with_cluster.group_by("_cluster")
        .agg(
            pl.col("ice_score").mean().fill_null(50.0).alias("mean_ice"),
            pl.col("peak_share").mean().alias("mean_peak"),
            pl.col("night_base_ratio").mean().alias("mean_night"),
            pl.col("volatility_cv").mean().alias("mean_vol"),
            pl.col("anomaly_rate").mean().alias("mean_anom"),
        )
        .sort("_cluster")
    )

    stats = {int(r["_cluster"]): r for r in summary.iter_rows(named=True)}
    remaining = set(stats.keys())
    mapping: dict[int, str] = {}

    if remaining:
        best_eff = max(remaining, key=lambda c: float(stats[c]["mean_ice"]))
        mapping[best_eff] = "eficiente_estable"
        remaining.remove(best_eff)

    if remaining:
        best_peak = max(remaining, key=lambda c: float(stats[c]["mean_peak"]))
        mapping[best_peak] = "pico_nocturno"
        remaining.remove(best_peak)

    if remaining:
        best_base = max(remaining, key=lambda c: float(stats[c]["mean_night"]))
        mapping[best_base] = "carga_base_elevada"
        remaining.remove(best_base)

    for cluster_id in sorted(remaining):
        row = stats[cluster_id]
        # Guardrail: only label as consumo_irregular if volatility or anomalies are truly elevated
        if float(row["mean_vol"]) >= 0.45 or float(row["mean_anom"]) >= 0.01:
            mapping[cluster_id] = "consumo_irregular"
        elif float(row["mean_peak"]) >= float(row["mean_night"]):
            mapping[cluster_id] = "pico_nocturno"
        else:
            mapping[cluster_id] = "carga_base_elevada"

    return mapping


def _build_feature_matrix(suff_df: pl.DataFrame, hourly_profiles: pl.DataFrame) -> np.ndarray:
    """Build 50/50 balanced clustering matrix from curve blocks/PCA and behavioral ratios."""
    ids = suff_df.select("household_id")
    pivoted = hourly_profiles.join(ids, on="household_id", how="inner").pivot(
        values="normalized_share", index="household_id", on="hour"
    )
    hour_cols = [str(h) for h in range(24)]
    for col in hour_cols:
        if col not in pivoted.columns:
            pivoted = pivoted.with_columns(pl.lit(0.0).alias(col))

    merged = ids.join(pivoted.select(["household_id", *hour_cols]), on="household_id", how="left")
    curve_24 = np.nan_to_num(
        merged.select(hour_cols).fill_null(0.0).to_numpy().astype(np.float64),
        nan=0.0,
    )

    # Compress 24 hourly shares into 4 interpretable diurnal blocks + up to 2 PCA shape axes
    blocks = np.column_stack(
        [
            curve_24[:, 0:6].sum(axis=1),
            curve_24[:, 6:18].sum(axis=1),
            curve_24[:, 18:21].sum(axis=1),
            curve_24[:, 21:24].sum(axis=1),
        ]
    )
    n_pca = min(2, suff_df.height, curve_24.shape[1])
    if n_pca >= 1 and suff_df.height >= 3:
        pca_feats = PCA(n_components=n_pca, random_state=42).fit_transform(curve_24)
        curve_summary = np.hstack([blocks, pca_feats])
    else:
        curve_summary = blocks

    shape_cols = ["peak_share", "load_factor", "night_base_ratio", "volatility_cv", "anomaly_rate"]
    shape_mat = np.nan_to_num(
        suff_df.select(shape_cols).fill_null(0.0).to_numpy().astype(np.float64),
        nan=0.0,
    )

    curve_scaled = StandardScaler().fit_transform(curve_summary) / np.sqrt(curve_summary.shape[1])
    shape_scaled = StandardScaler().fit_transform(shape_mat) / np.sqrt(shape_mat.shape[1])
    return np.hstack([curve_scaled, shape_scaled])


def _compute_silhouette_sweep(matrix: np.ndarray, random_state: int) -> dict[str, float]:
    """Audit cluster separation across k in {3, 4, 5} for transparency."""
    n = matrix.shape[0]
    sweep: dict[str, float] = {}
    for k in (3, 4, 5):
        if n <= k:
            continue
        labels = KMeans(n_clusters=k, random_state=random_state, n_init=10).fit_predict(matrix)
        if np.unique(labels).size >= 2:
            sweep[f"k={k}"] = round(float(silhouette_score(matrix, labels)), 4)
    return sweep


def segment_households(
    ice_scores: pl.DataFrame,
    hourly_profiles: pl.DataFrame,
    n_clusters: int = 4,
    random_state: int = 42,
) -> SegmentationResult:
    """Segment sufficient households with balanced K-Means, guardrails, Silhouette, and ARI."""
    suff_df = ice_scores.filter(pl.col("coverage_status") == "sufficient").sort("household_id")
    insuff_df = ice_scores.filter(pl.col("coverage_status") != "sufficient").sort("household_id")

    n_suff = suff_df.height
    silhouette_rows: list[dict[str, Any]] = []
    silhouette_sweep: dict[str, float] = {}
    global_sil = 0.0
    stability_ari = 1.0

    if n_suff == 0:
        seg_suff = suff_df.with_columns(
            pl.lit("", dtype=pl.String).alias("segment"),
            pl.lit("", dtype=pl.String).alias("segment_label"),
        )
    elif n_suff < 4:
        # Small cohorts (<4 sufficient homes) use transparent deterministic rules
        seg_keys = [
            _rule_based_segment(
                float(r["peak_share"] or 0.0),
                float(r["night_base_ratio"] or 0.0),
                float(r["volatility_cv"] or 0.0),
                float(r["anomaly_rate"] or 0.0),
            )
            for r in suff_df.iter_rows(named=True)
        ]
        seg_labels = [CANONICAL_SEGMENT_LABELS[k] for k in seg_keys]
        seg_suff = suff_df.with_columns(
            pl.Series("segment", seg_keys, dtype=pl.String),
            pl.Series("segment_label", seg_labels, dtype=pl.String),
        )
        counts: dict[str, int] = {}
        for k in seg_keys:
            counts[k] = counts.get(k, 0) + 1
        for seg_key, count in counts.items():
            silhouette_rows.append(
                {
                    "segment": seg_key,
                    "label": CANONICAL_SEGMENT_LABELS[seg_key],
                    "count": count,
                    "silhouette": 0.0,
                }
            )
    else:
        effective_k = min(n_clusters, n_suff)
        matrix = _build_feature_matrix(suff_df, hourly_profiles)
        model = KMeans(n_clusters=effective_k, random_state=random_state, n_init=10)
        raw_labels = model.fit_predict(matrix)

        silhouette_sweep = _compute_silhouette_sweep(matrix, random_state)

        ari_scores: list[float] = []
        for seed in STABILITY_SEEDS:
            if seed == random_state:
                continue
            alt_labels = KMeans(n_clusters=effective_k, random_state=seed, n_init=10).fit_predict(
                matrix
            )
            ari_scores.append(float(adjusted_rand_score(raw_labels, alt_labels)))
        stability_ari = float(np.mean(ari_scores)) if ari_scores else 1.0

        unique_clusters = np.unique(raw_labels)
        if unique_clusters.size >= 2 and n_suff > unique_clusters.size:
            global_sil = float(silhouette_score(matrix, raw_labels))
            sample_sils = silhouette_samples(matrix, raw_labels)
        else:
            global_sil = 0.0
            sample_sils = np.zeros(n_suff, dtype=np.float64)

        cluster_to_segment = _map_clusters_to_segments(suff_df, raw_labels)
        seg_keys = [cluster_to_segment[int(c)] for c in raw_labels]
        seg_labels = [CANONICAL_SEGMENT_LABELS[k] for k in seg_keys]

        seg_suff = suff_df.with_columns(
            pl.Series("segment", seg_keys, dtype=pl.String),
            pl.Series("segment_label", seg_labels, dtype=pl.String),
        )

        sil_df = pl.DataFrame(
            {
                "segment": seg_keys,
                "label": seg_labels,
                "sil": sample_sils.tolist(),
            }
        )
        grouped = sil_df.group_by(["segment", "label"]).agg(
            pl.len().alias("count"),
            pl.col("sil").mean().alias("silhouette"),
        )
        order_index = {k: i for i, k in enumerate(CANONICAL_SEGMENT_LABELS.keys())}
        for row in sorted(
            grouped.iter_rows(named=True),
            key=lambda r: order_index.get(str(r["segment"]), 99),
        ):
            silhouette_rows.append(
                {
                    "segment": str(row["segment"]),
                    "label": str(row["label"]),
                    "count": int(row["count"]),
                    "silhouette": round(float(row["silhouette"]), 4),
                }
            )

    seg_insuff = insuff_df.with_columns(
        pl.lit(INSUFFICIENT_SEGMENT).alias("segment"),
        pl.lit(INSUFFICIENT_SEGMENT_LABEL).alias("segment_label"),
    )

    assignments = pl.concat([seg_suff, seg_insuff], how="vertical").sort("household_id")

    hh_seg = assignments.select(["household_id", "segment"])
    with_seg = hourly_profiles.join(hh_seg, on="household_id", how="left")
    seg_hourly = with_seg.group_by(["segment", "hour"]).agg(
        pl.col("household_kwh").mean().round(4).alias("segment_avg_kwh")
    )
    enriched_profiles = (
        with_seg.join(seg_hourly, on=["segment", "hour"], how="left")
        .with_columns(pl.col("segment_avg_kwh").fill_null(0.0))
        .drop("segment")
        .sort(["household_id", "hour"])
    )

    return SegmentationResult(
        assignments=assignments,
        hourly_profiles=enriched_profiles,
        global_silhouette=round(global_sil, 4),
        stability_ari=round(stability_ari, 4),
        silhouette_rows=silhouette_rows,
        silhouette_sweep=silhouette_sweep,
    )
