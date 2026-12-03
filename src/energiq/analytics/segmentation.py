"""Hybrid K-Means behavioral segmentation with balanced feature weighting and guardrails."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
from sklearn.cluster import KMeans
from sklearn.metrics import adjusted_rand_score, silhouette_samples, silhouette_score
from sklearn.preprocessing import RobustScaler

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
    active_k: int = 0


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
    has_personal = "personal_peak_share" in df_with_cluster.columns
    has_daytime = "daytime_share" in df_with_cluster.columns
    summary = (
        df_with_cluster.group_by("_cluster")
        .agg(
            pl.col("ice_score").mean().fill_null(50.0).alias("mean_ice"),
            pl.col("peak_share").mean().alias("mean_peak"),
            pl.col("night_base_ratio").mean().alias("mean_night"),
            pl.col("volatility_cv").mean().alias("mean_vol"),
            pl.col("anomaly_rate").mean().alias("mean_anom"),
            (
                pl.col("personal_peak_share").mean().fill_null(0.20)
                if has_personal
                else pl.col("peak_share").mean()
            ).alias("mean_personal_peak"),
            (pl.col("daytime_share").mean().fill_null(0.50) if has_daytime else pl.lit(0.50)).alias(
                "mean_daytime"
            ),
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
        all_c = list(stats.keys())
        avg_night = max(float(np.mean([float(stats[c]["mean_night"]) for c in all_c])), 1e-6)
        avg_vol = max(float(np.mean([float(stats[c]["mean_vol"]) for c in all_c])), 1e-6)
        avg_anom = max(float(np.mean([float(stats[c]["mean_anom"]) for c in all_c])), 1e-6)
        avg_ppeak = max(
            float(np.mean([float(stats[c]["mean_personal_peak"]) for c in all_c])), 1e-6
        )
        avg_peak = max(float(np.mean([float(stats[c]["mean_peak"]) for c in all_c])), 1e-6)
        avg_noct = max(
            float(np.mean([max(0.05, 1.0 - float(stats[c]["mean_daytime"])) for c in all_c])),
            1e-6,
        )

        # Assign remaining clusters by dominant relative behavioral excess (1-to-1 when <= 3 left)
        dim_scores: dict[int, dict[str, float]] = {}
        for c in remaining:
            row = stats[c]
            noct_share = max(0.05, 1.0 - float(row["mean_daytime"]))
            dim_scores[c] = {
                "carga_base_elevada": float(row["mean_night"]) / avg_night,
                "pico_nocturno": (
                    0.45 * (float(row["mean_peak"]) / avg_peak)
                    + 0.30 * (float(row["mean_personal_peak"]) / avg_ppeak)
                    + 0.25 * (noct_share / avg_noct)
                ),
                "consumo_irregular": (
                    0.65 * (float(row["mean_vol"]) / avg_vol)
                    + 0.35 * (float(row["mean_anom"]) / avg_anom)
                ),
            }

        available_dims = {"carga_base_elevada", "pico_nocturno", "consumo_irregular"}
        while remaining and available_dims:
            best_pair = max(
                ((c, d) for c in remaining for d in available_dims),
                key=lambda pair: dim_scores[pair[0]][pair[1]],
            )
            c_win, d_win = best_pair
            mapping[c_win] = d_win
            remaining.remove(c_win)
            available_dims.remove(d_win)

        for c in sorted(remaining):
            mapping[c] = max(dim_scores[c], key=lambda d: dim_scores[c][d])

    return mapping


def _build_feature_matrix(suff_df: pl.DataFrame, hourly_profiles: pl.DataFrame) -> np.ndarray:
    """Build winsorized orthogonal 6-feature 24h matrix scaled with RobustScaler."""
    enriched_df = suff_df
    need_personal = "personal_peak_share" not in enriched_df.columns
    need_daytime = "daytime_share" not in enriched_df.columns
    if (need_personal or need_daytime) and not hourly_profiles.is_empty():
        prof = hourly_profiles
        if "normalized_share" not in prof.columns:
            prof = prof.with_columns(
                pl.col("household_kwh").sum().over("household_id").alias("_csum")
            ).with_columns(
                pl.when(pl.col("_csum") > 0.0)
                .then(pl.col("household_kwh") / pl.col("_csum"))
                .otherwise(0.0)
                .alias("normalized_share")
            )
        peak_df = (
            prof.sort(["household_id", "household_kwh", "hour"], descending=[False, True, False])
            .group_by("household_id", maintain_order=True)
            .first()
            .select(
                pl.col("household_id"),
                pl.col("hour").cast(pl.Int32).alias("_pk_hr"),
            )
        )
        derived_24h = (
            prof.join(peak_df, on="household_id", how="left")
            .group_by("household_id")
            .agg(
                pl.col("normalized_share")
                .filter(((pl.col("hour") - pl.col("_pk_hr")) % 24).is_in([0, 1, 23]))
                .sum()
                .fill_null(0.0)
                .alias("_derived_personal_peak_share"),
                pl.col("normalized_share")
                .filter(pl.col("hour").is_between(6, 17))
                .sum()
                .fill_null(0.0)
                .alias("_derived_daytime_share"),
            )
        )
        enriched_df = enriched_df.join(derived_24h, on="household_id", how="left")
        if need_personal:
            enriched_df = enriched_df.with_columns(
                pl.col("_derived_personal_peak_share")
                .fill_null(pl.col("peak_share"))
                .alias("personal_peak_share")
            )
        if need_daytime:
            enriched_df = enriched_df.with_columns(
                pl.col("_derived_daytime_share").fill_null(0.5).alias("daytime_share")
            )
    else:
        if need_personal:
            enriched_df = enriched_df.with_columns(
                pl.col("peak_share").fill_null(0.0).alias("personal_peak_share")
            )
        if need_daytime:
            enriched_df = enriched_df.with_columns(pl.lit(0.5).alias("daytime_share"))

    shape_cols = [
        "peak_share",
        "personal_peak_share",
        "daytime_share",
        "night_base_ratio",
        "volatility_cv",
        "load_factor",
    ]
    shape_mat = np.nan_to_num(
        enriched_df.select(shape_cols).fill_null(0.0).to_numpy().astype(np.float64),
        nan=0.0,
    )
    if shape_mat.shape[0] >= 6:
        lo = np.percentile(shape_mat, 5, axis=0)
        hi = np.percentile(shape_mat, 95, axis=0)
        shape_mat = np.clip(shape_mat, lo, hi)
    return RobustScaler().fit_transform(shape_mat)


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
    active_k = 0

    if n_suff == 0:
        active_k = 0
        seg_suff = suff_df.with_columns(
            pl.lit("", dtype=pl.String).alias("segment"),
            pl.lit("", dtype=pl.String).alias("segment_label"),
        )
    elif n_suff < 4:
        active_k = 1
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
        matrix = _build_feature_matrix(suff_df, hourly_profiles)
        silhouette_sweep = _compute_silhouette_sweep(matrix, random_state)

        # Evaluate k in {3, 4} enforcing min_cluster_size >= 3 to prevent singletons
        candidates: list[tuple[int, float, np.ndarray]] = []
        for k_cand in (4, 3):
            if k_cand > min(n_clusters, n_suff) and k_cand != 3:
                continue
            if n_suff <= k_cand:
                continue
            cand_labels = KMeans(
                n_clusters=k_cand, random_state=random_state, n_init=10
            ).fit_predict(matrix)
            _, counts = np.unique(cand_labels, return_counts=True)
            if counts.size >= 2 and int(counts.min()) >= 3:
                sil = float(silhouette_score(matrix, cand_labels))
                candidates.append((k_cand, sil, cand_labels))

        if candidates:
            # Prefer highest silhouette; tie-break within 0.02 in favor of requested n_clusters
            best_sil = max(c[1] for c in candidates)
            near_best = [c for c in candidates if best_sil - c[1] <= 0.02]
            chosen = next(
                (c for c in near_best if c[0] == min(n_clusters, 4)),
                max(candidates, key=lambda c: c[1]),
            )
            effective_k, _, raw_labels = chosen
        else:
            effective_k = min(2, n_suff) if n_suff >= 6 else min(n_clusters, n_suff)
            raw_labels = KMeans(
                n_clusters=effective_k, random_state=random_state, n_init=10
            ).fit_predict(matrix)

        active_k = int(effective_k)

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
        active_k=active_k if active_k > 0 else len(silhouette_rows),
    )
