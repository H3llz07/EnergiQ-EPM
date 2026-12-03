"""Peer-relative hybrid ICE (0-100) scoring with optional stratum stratification."""

from dataclasses import dataclass, field
from typing import Any

import numpy as np
import polars as pl
from scipy.stats import rankdata, spearmanr

BASE_ICE_WEIGHTS: dict[str, float] = {
    "curva_punta": 0.35,
    "estabilidad": 0.25,
    "carga_base": 0.25,
    "calidad_electrica": 0.15,
}

SUBINDEX_ORDER = ("curva_punta", "estabilidad", "carga_base", "calidad_electrica")
MIN_PEER_GROUP_SIZE = 15


@dataclass(frozen=True)
class IceResult:
    scores: pl.DataFrame
    active_subindices: list[str]
    active_weights: dict[str, float]
    has_power_quality: bool
    sensitivity: list[dict[str, Any]]
    peer_stratification_used: bool = False
    assumptions: list[str] = field(default_factory=list)


def _peer_score(values: np.ndarray, *, higher_is_better: bool) -> np.ndarray:
    """Scale peer values smoothly into [2, 98] using P5..P95 core and tanh tail compression."""
    if values.size == 0:
        return np.array([], dtype=np.float64)
    clean = np.nan_to_num(values.astype(np.float64), nan=0.0, posinf=0.0, neginf=0.0)
    lo = float(np.percentile(clean, 5))
    hi = float(np.percentile(clean, 95))
    if hi - lo <= 1e-12:
        lo = float(np.min(clean))
        hi = float(np.max(clean))
    if hi - lo <= 1e-12:
        return np.full(clean.shape, 75.0, dtype=np.float64)
    core = (clean - lo) / (hi - lo)
    norm = np.where(
        core < 0.0,
        0.05 - 0.03 * np.tanh(-core),
        np.where(
            core > 1.0,
            0.95 + 0.03 * np.tanh(core - 1.0),
            0.05 + 0.90 * core,
        ),
    )
    if not higher_is_better:
        norm = 1.0 - norm
    return norm * 100.0


def _stratified_peer_score(
    values: np.ndarray,
    peer_groups: list[str],
    *,
    higher_is_better: bool,
) -> np.ndarray:
    """Apply P5..P95 peer scoring within each peer_group independently."""
    out = np.zeros(values.size, dtype=np.float64)
    group_indices: dict[str, list[int]] = {}
    for idx, grp in enumerate(peer_groups):
        group_indices.setdefault(grp, []).append(idx)
    for indices in group_indices.values():
        idx_arr = np.asarray(indices, dtype=np.int64)
        out[idx_arr] = _peer_score(values[idx_arr], higher_is_better=higher_is_better)
    return out


def _resolve_active_weights(has_power_quality: bool) -> tuple[list[str], dict[str, float]]:
    if has_power_quality:
        active = list(SUBINDEX_ORDER)
        weights = dict(BASE_ICE_WEIGHTS)
    else:
        active = ["curva_punta", "estabilidad", "carga_base"]
        raw = {k: BASE_ICE_WEIGHTS[k] for k in active}
        total = sum(raw.values())
        weights = {k: v / total for k, v in raw.items()}
    return active, weights


def _entropy_weights(matrix: np.ndarray, active_subindices: list[str]) -> dict[str, float]:
    """Compute Shannon-entropy / dispersion objective weights summing to 1.0."""
    n_rows, n_cols = matrix.shape
    if n_rows <= 1 or n_cols == 0:
        uniform = 1.0 / max(1, n_cols)
        return {k: uniform for k in active_subindices}

    shifted = np.clip(matrix, 0.0, None) + 1e-6
    col_sums = shifted.sum(axis=0, keepdims=True)
    probs = shifted / np.where(col_sums > 0, col_sums, 1.0)
    k_const = 1.0 / np.log(n_rows)
    entropies = -k_const * np.sum(probs * np.log(probs), axis=0)
    divergence = np.clip(1.0 - entropies, 0.0, None)

    if float(divergence.sum()) <= 1e-12:
        variances = np.var(matrix, axis=0)
        if float(variances.sum()) <= 1e-12:
            uniform = 1.0 / n_cols
            return {k: uniform for k in active_subindices}
        weights_arr = variances / variances.sum()
    else:
        weights_arr = divergence / divergence.sum()

    return {k: float(w) for k, w in zip(active_subindices, weights_arr, strict=True)}


def evaluate_weight_scheme(
    base_scores: np.ndarray,
    alt_scores: np.ndarray,
    scheme_name: str,
) -> dict[str, Any]:
    """Compare alternative ICE scores against base scores with Spearman rho and Top-20 overlap."""
    n = base_scores.size
    if n <= 1:
        return {
            "scheme": scheme_name,
            "spearman_rho": 1.0,
            "mean_rank_shift": 0.0,
            "top_20_agreement": 1.0,
        }

    if np.allclose(base_scores, alt_scores, atol=1e-9):
        rho = 1.0
    elif np.std(base_scores) <= 1e-12 or np.std(alt_scores) <= 1e-12:
        rho = 0.0
    else:
        stat = spearmanr(base_scores, alt_scores)
        rho = 1.0 if np.isnan(stat.statistic) else float(stat.statistic)

    ranks_base = rankdata(-base_scores, method="average")
    ranks_alt = rankdata(-alt_scores, method="average")
    mean_shift = float(np.mean(np.abs(ranks_base - ranks_alt)))

    top_k = min(n, min(20, max(3, round(n * 0.20))))
    top_base = set(np.argsort(-base_scores)[:top_k].tolist())
    top_alt = set(np.argsort(-alt_scores)[:top_k].tolist())
    top_agreement = len(top_base.intersection(top_alt)) / float(top_k)

    return {
        "scheme": scheme_name,
        "spearman_rho": round(float(np.clip(rho, -1.0, 1.0)), 4),
        "mean_rank_shift": round(mean_shift, 2),
        "top_20_agreement": round(top_agreement, 4),
    }


def _resolve_peer_groups(
    suff_df: pl.DataFrame,
    min_peer_group_size: int,
) -> tuple[list[str], bool]:
    """Group sufficient homes by stratum when cohort count >= min_peer_group_size."""
    if "stratum" not in suff_df.columns:
        return ["Portafolio global"] * suff_df.height, False

    strata_vals = suff_df["stratum"].to_list()
    counts: dict[int, int] = {}
    for val in strata_vals:
        if val is not None:
            s_int = int(val)
            counts[s_int] = counts.get(s_int, 0) + 1

    peer_groups: list[str] = []
    stratified = False
    for val in strata_vals:
        if val is not None and counts.get(int(val), 0) >= min_peer_group_size:
            peer_groups.append(f"Estrato {int(val)}")
            stratified = True
        else:
            peer_groups.append("Portafolio global")
    return peer_groups, stratified


def compute_ice_scores(
    household_features: pl.DataFrame,
    customers: pl.DataFrame | None = None,
    min_peer_group_size: int = MIN_PEER_GROUP_SIZE,
) -> IceResult:
    """Compute peer-relative, size-invariant ICE scores and Spearman weight sensitivity."""
    features_with_cust = household_features
    if customers is not None and not customers.is_empty():
        cust_cols = [c for c in ("stratum", "municipality") if c in customers.columns]
        missing_in_feat = [c for c in cust_cols if c not in features_with_cust.columns]
        if missing_in_feat:
            features_with_cust = features_with_cust.join(
                customers.select(["household_id", *missing_in_feat]).unique(
                    subset=["household_id"], keep="first"
                ),
                on="household_id",
                how="left",
            )

    if features_with_cust.is_empty():
        empty = features_with_cust.with_columns(
            pl.lit(None, dtype=pl.Float64).alias("curva_punta"),
            pl.lit(None, dtype=pl.Float64).alias("estabilidad"),
            pl.lit(None, dtype=pl.Float64).alias("carga_base"),
            pl.lit(None, dtype=pl.Float64).alias("calidad_electrica"),
            pl.lit(None, dtype=pl.Float64).alias("ice_score"),
            pl.lit("Portafolio global", dtype=pl.String).alias("peer_group"),
        )
        active, weights = _resolve_active_weights(False)
        return IceResult(
            scores=empty,
            active_subindices=active,
            active_weights=weights,
            has_power_quality=False,
            sensitivity=[],
            peer_stratification_used=False,
        )

    has_pf = (
        "power_factor_mean" in features_with_cust.columns
        and features_with_cust["power_factor_mean"].is_not_null().any()
    )
    has_volt = (
        "voltage_deviation_pct" in features_with_cust.columns
        and features_with_cust["voltage_deviation_pct"].is_not_null().any()
    )
    has_power_quality = bool(has_pf or has_volt)
    active_subindices, active_weights = _resolve_active_weights(has_power_quality)

    suff_df = features_with_cust.filter(pl.col("coverage_status") == "sufficient")
    insuff_df = features_with_cust.filter(pl.col("coverage_status") != "sufficient")

    sensitivity: list[dict[str, Any]] = []
    peer_stratification_used = False

    if suff_df.is_empty():
        scored_suff = suff_df.with_columns(
            pl.lit(None, dtype=pl.Float64).alias("curva_punta"),
            pl.lit(None, dtype=pl.Float64).alias("estabilidad"),
            pl.lit(None, dtype=pl.Float64).alias("carga_base"),
            pl.lit(None, dtype=pl.Float64).alias("calidad_electrica"),
            pl.lit(None, dtype=pl.Float64).alias("ice_score"),
            pl.lit("Portafolio global", dtype=pl.String).alias("peer_group"),
        )
    else:
        peer_groups, peer_stratification_used = _resolve_peer_groups(
            suff_df, min_peer_group_size=min_peer_group_size
        )

        sin_peak_score = _stratified_peer_score(
            suff_df["peak_share"].fill_null(0.0).to_numpy(),
            peer_groups,
            higher_is_better=False,
        )
        lf_score = _stratified_peer_score(
            suff_df["load_factor"].fill_null(0.0).to_numpy(),
            peer_groups,
            higher_is_better=True,
        )
        if (
            "personal_peak_share" in suff_df.columns
            and suff_df["personal_peak_share"].drop_nulls().len() > 0
        ):
            personal_peak_score = _stratified_peer_score(
                suff_df["personal_peak_share"].fill_null(0.0).to_numpy(),
                peer_groups,
                higher_is_better=False,
            )
            curva_punta = 0.45 * sin_peak_score + 0.25 * personal_peak_score + 0.30 * lf_score
        else:
            curva_punta = 0.70 * sin_peak_score + 0.30 * lf_score

        vol_score = _stratified_peer_score(
            suff_df["volatility_cv"].to_numpy(), peer_groups, higher_is_better=False
        )
        anom_score = _stratified_peer_score(
            suff_df["anomaly_rate"].to_numpy(), peer_groups, higher_is_better=False
        )
        estabilidad = 0.65 * vol_score + 0.35 * anom_score

        carga_base = _stratified_peer_score(
            suff_df["night_base_ratio"].to_numpy(), peer_groups, higher_is_better=False
        )

        subindex_arrays: dict[str, np.ndarray] = {
            "curva_punta": curva_punta,
            "estabilidad": estabilidad,
            "carga_base": carga_base,
        }

        calidad_arr: np.ndarray | None = None
        if has_power_quality:
            parts: list[np.ndarray] = []
            if has_pf:
                pf_vals = suff_df["power_factor_mean"].fill_null(
                    suff_df["power_factor_mean"].median() or 0.92
                )
                parts.append(
                    _stratified_peer_score(pf_vals.to_numpy(), peer_groups, higher_is_better=True)
                )
            if has_volt:
                v_vals = suff_df["voltage_deviation_pct"].fill_null(
                    suff_df["voltage_deviation_pct"].median() or 1.5
                )
                parts.append(
                    _stratified_peer_score(v_vals.to_numpy(), peer_groups, higher_is_better=False)
                )
            calidad_arr = np.mean(np.vstack(parts), axis=0)
            subindex_arrays["calidad_electrica"] = calidad_arr

        matrix = np.column_stack([subindex_arrays[k] for k in active_subindices])
        base_w = np.array([active_weights[k] for k in active_subindices], dtype=np.float64)
        equal_w = np.full(len(active_subindices), 1.0 / len(active_subindices), dtype=np.float64)
        entropy_w_map = _entropy_weights(matrix, active_subindices)
        entropy_w = np.array([entropy_w_map[k] for k in active_subindices], dtype=np.float64)

        base_ice = np.clip(matrix @ base_w, 0.0, 100.0)
        equal_ice = np.clip(matrix @ equal_w, 0.0, 100.0)
        entropy_ice = np.clip(matrix @ entropy_w, 0.0, 100.0)

        sensitivity = [
            evaluate_weight_scheme(base_ice, base_ice, "Base (Experto)"),
            evaluate_weight_scheme(base_ice, equal_ice, "Pesos iguales"),
            evaluate_weight_scheme(base_ice, entropy_ice, "Entropía / Varianza"),
        ]

        calidad_series = (
            pl.Series("calidad_electrica", np.round(calidad_arr, 2), dtype=pl.Float64)
            if calidad_arr is not None
            else pl.Series("calidad_electrica", [None] * suff_df.height, dtype=pl.Float64)
        )

        if (
            "solar_export_share" in suff_df.columns
            and suff_df["solar_export_share"].fill_null(0.0).max() > 0.05
        ):
            prosumer_mask = (suff_df["solar_export_share"].fill_null(0.0) > 0.05).to_list()
            peer_groups_display = [
                f"{grp} · Prosumidor solar" if is_pros else grp
                for grp, is_pros in zip(peer_groups, prosumer_mask, strict=True)
            ]
        else:
            peer_groups_display = peer_groups

        scored_suff = suff_df.with_columns(
            pl.Series("curva_punta", np.round(curva_punta, 2), dtype=pl.Float64),
            pl.Series("estabilidad", np.round(estabilidad, 2), dtype=pl.Float64),
            pl.Series("carga_base", np.round(carga_base, 2), dtype=pl.Float64),
            calidad_series,
            pl.Series("ice_score", np.round(base_ice, 2), dtype=pl.Float64),
            pl.Series("peer_group", peer_groups_display, dtype=pl.String),
        )

    scored_insuff = insuff_df.with_columns(
        pl.lit(None, dtype=pl.Float64).alias("curva_punta"),
        pl.lit(None, dtype=pl.Float64).alias("estabilidad"),
        pl.lit(None, dtype=pl.Float64).alias("carga_base"),
        pl.lit(None, dtype=pl.Float64).alias("calidad_electrica"),
        pl.lit(None, dtype=pl.Float64).alias("ice_score"),
        pl.lit("Cobertura insuficiente", dtype=pl.String).alias("peer_group"),
    )

    combined = pl.concat([scored_suff, scored_insuff], how="vertical").sort("household_id")

    assumptions: list[str] = []
    if not suff_df.is_empty():
        assumptions.append(
            "Normalización relativa ICE entre P5–P95 mapeada a [5, 95] con suavizado "
            "monotónico de colas hacia [2, 98] para distinguir hogares evaluados de "
            "casos sin cobertura."
        )
        if (
            "solar_export_share" in suff_df.columns
            and float(suff_df["solar_export_share"].fill_null(0.0).max() or 0.0) > 0.05
        ):
            assumptions.append(
                "Prosumidores solares (>5% exportación): factor de potencia y denominadores "
                "ICE evaluados sobre flujo bidireccional (importación + exportación) "
                "para evitar distorsiones por consumo neto cercano a cero al mediodía."
            )
        if not peer_stratification_used:
            has_valid_stratum = (
                "stratum" in suff_df.columns
                and suff_df.filter(
                    pl.col("stratum").is_not_null()
                    & (pl.col("stratum").cast(pl.String).str.strip_chars() != "")
                ).height
                > 0
            )
            if not has_valid_stratum:
                assumptions.append(
                    "Estratificación por estrato desactivada (variable 'stratum' ausente por "
                    f"protección de datos; evaluación sobre cohorte global N={suff_df.height})."
                )
            else:
                assumptions.append(
                    "Estratificación por estrato desactivada (ningún estrato alcanza soporte "
                    f">= min_peer_group_size={min_peer_group_size}; evaluación sobre cohorte "
                    f"global N={suff_df.height})."
                )
        if "monthly_kwh" in suff_df.columns and suff_df.height >= 3:
            kwh_arr = suff_df["monthly_kwh"].fill_null(0.0).to_numpy()
            if np.std(kwh_arr) > 1e-12 and np.std(base_ice) > 1e-12:
                kwh_stat = spearmanr(kwh_arr, base_ice)
                kwh_rho = float(kwh_stat.statistic) if not np.isnan(kwh_stat.statistic) else 0.0
                kwh_p = float(kwh_stat.pvalue) if not np.isnan(kwh_stat.pvalue) else 1.0
                assumptions.append(
                    f"Correlación observada ICE vs monthly_kwh en cohorte suficiente: "
                    f"rho={kwh_rho:.3f} (p={kwh_p:.3f})."
                )

    return IceResult(
        scores=combined,
        active_subindices=active_subindices,
        active_weights=active_weights,
        has_power_quality=has_power_quality,
        sensitivity=sensitivity,
        peer_stratification_used=peer_stratification_used,
        assumptions=assumptions,
    )
