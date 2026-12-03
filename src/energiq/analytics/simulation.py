"""El Niño portfolio simulation (monotonic + CI 90% bootstrap) and household action simulation."""

from typing import Any

import numpy as np
import polars as pl

from energiq.analytics.tariff_risk import (
    DEFAULT_TARIFF_COP_PER_KWH,
    HIGH_RISK_THRESHOLD_PROB,
    HIGH_RISK_THRESHOLD_SCORE,
    MORA_DAYS_THRESHOLD,
    OVERDUE_LOG_REF_DAYS,
    SEVERE_OPEN_ARREARS_DAYS,
    predict_calibrated_probability,
    resolve_effective_tariff_vector,
)
from energiq.config import ElNinoScenariosConfig

MAX_HOUSEHOLD_SAVING_RATIO = 0.55
DEFAULT_COLLECTIVE_COHORT = 250_000
MODEL_HIGH_RISK_PROB = HIGH_RISK_THRESHOLD_PROB
BOOTSTRAP_REPLICATES = 400
BOOTSTRAP_SEED = 42

# Public physical/regulatory conversion factors (XM / EPM / CAC & UPME Res. 000085 de 2026)
NARE_GUATAPE_USEFUL_GWH = 4096.0
NARE_GUATAPE_USEFUL_MM3 = 1070.21
NARE_GUATAPE_GWH_PER_MM3 = NARE_GUATAPE_USEFUL_GWH / NARE_GUATAPE_USEFUL_MM3
OLYMPIC_POOL_M3 = 2500.0
UPME_EFFICIENCY_TCO2_PER_MWH = 0.607
UPME_SIN_AVG_TCO2_PER_MWH = 0.21742


def compute_hydro_thermal_equivalency(cohort_saved_gwh: float) -> dict[str, float]:
    """Translate cohort GWh saved into Nare-Guatapé water preserved and UPME CO2 avoided."""
    safe_gwh = max(0.0, float(cohort_saved_gwh))
    water_m3 = round((safe_gwh / NARE_GUATAPE_GWH_PER_MM3) * 1_000_000.0, 0)
    pools = round(water_m3 / OLYMPIC_POOL_M3, 1)
    mwh = safe_gwh * 1000.0
    return {
        "hydro_water_preserved_m3": water_m3,
        "hydro_olympic_pools_equiv": pools,
        "co2_avoided_tons_marginal": round(mwh * UPME_EFFICIENCY_TCO2_PER_MWH, 1),
        "co2_avoided_tons_sin_avg": round(mwh * UPME_SIN_AVG_TCO2_PER_MWH, 1),
    }


def _build_model_feature_matrix(
    df: pl.DataFrame,
    feature_names: list[str],
    bill_scale: float,
    *,
    bill_multiplier: float = 1.0,
    trend_delta: float = 0.0,
    peak_multiplier: float = 1.0,
) -> np.ndarray:
    """Assemble feature matrix aligned with payment_model.json for counterfactual evaluation."""
    n = df.height
    cols: list[np.ndarray] = []
    safe_scale = max(1.0, bill_scale)
    current_bill = (
        df["current_bill_cop"].fill_null(0.0).to_numpy().astype(np.float64)
        if "current_bill_cop" in df.columns
        else np.zeros(n, dtype=np.float64)
    )
    days_overdue = (
        df["days_overdue"].fill_null(0).to_numpy().astype(np.float64)
        if "days_overdue" in df.columns
        else np.zeros(n, dtype=np.float64)
    )

    for fname in feature_names:
        if fname == "_bill_ratio":
            arr = np.clip((current_bill * bill_multiplier) / safe_scale, 0.0, 2.0)
        elif fname == "_bill_trend":
            if "bill_trend" in df.columns:
                base_trend = df["bill_trend"].fill_null(0.0).to_numpy().astype(np.float64)
            elif "_bill_trend" in df.columns:
                base_trend = df["_bill_trend"].fill_null(0.0).to_numpy().astype(np.float64)
            else:
                base_trend = np.zeros(n, dtype=np.float64)
            arr = np.clip(base_trend + trend_delta, -0.5, 1.0)
        elif fname == "_notifications_norm":
            if "notifications_norm" in df.columns:
                arr = np.clip(
                    df["notifications_norm"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            elif "_notifications_norm" in df.columns:
                arr = np.clip(
                    df["_notifications_norm"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            else:
                arr = np.zeros(n, dtype=np.float64)
        elif fname == "_subsidy_share":
            if "subsidy_share" in df.columns:
                arr = np.clip(
                    df["subsidy_share"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            elif "_subsidy_share" in df.columns:
                arr = np.clip(
                    df["_subsidy_share"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            else:
                arr = np.zeros(n, dtype=np.float64)
        elif fname == "_prior_overdue_norm":
            arr = np.clip(
                np.log1p(np.maximum(0.0, days_overdue)) / np.log1p(OVERDUE_LOG_REF_DAYS),
                0.0,
                1.0,
            )
        elif fname == "_prior_mora_rate":
            if "prior_mora_rate" in df.columns:
                arr = np.clip(
                    df["prior_mora_rate"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            elif "_prior_mora_rate" in df.columns:
                arr = np.clip(
                    df["_prior_mora_rate"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0
                )
            else:
                arr = np.zeros(n, dtype=np.float64)
        elif fname in df.columns:
            arr = df[fname].fill_null(0.0).to_numpy().astype(np.float64)
            if fname == "peak_share":
                arr = np.clip(arr * peak_multiplier, 0.0, 1.0)
        else:
            arr = np.zeros(n, dtype=np.float64)
        cols.append(arr)
    return np.nan_to_num(np.column_stack(cols), nan=0.0)


def _bootstrap_el_nino_ci90(
    hh_peak_kw: np.ndarray,
    hh_peak_block_kwh: np.ndarray,
    cohort_scale_households: int,
    peak_shift_pct: float,
    adoption_rate: float,
    horizon_months: int,
    point_mw: float,
    point_gwh: float,
) -> tuple[dict[str, float], dict[str, float]]:
    """Compute deterministic 90% bootstrap CI (B=400, seed=42) over sufficient households."""
    n = len(hh_peak_kw)
    if n == 0 or adoption_rate <= 0.0 or peak_shift_pct <= 0.0:
        return {"lower": 0.0, "upper": 0.0}, {"lower": 0.0, "upper": 0.0}

    rng = np.random.default_rng(BOOTSTRAP_SEED)
    indices = rng.integers(0, n, size=(BOOTSTRAP_REPLICATES, n))
    scale = float(cohort_scale_households) / float(n)

    mw_samples = (hh_peak_kw[indices].sum(axis=1) * peak_shift_pct * adoption_rate / 1000.0) * scale
    # 35% net conservation on shifted peak energy per day
    daily_saved = hh_peak_block_kwh[indices].sum(axis=1) * peak_shift_pct * adoption_rate * 0.35
    gwh_samples = ((daily_saved * 30.0 * horizon_months) / 1_000_000.0) * scale

    mw_low, mw_high = np.percentile(mw_samples, [5.0, 95.0])
    gwh_low, gwh_high = np.percentile(gwh_samples, [5.0, 95.0])

    mw_ci = {
        "lower": round(min(point_mw, float(mw_low)), 3),
        "upper": round(max(point_mw, float(mw_high)), 3),
    }
    gwh_ci = {
        "lower": round(min(point_gwh, float(gwh_low)), 3),
        "upper": round(max(point_gwh, float(gwh_high)), 3),
    }
    return mw_ci, gwh_ci


def _compute_vulnerability_vector(
    suff: pl.DataFrame,
    bill_scale: float,
    bill_multiplier: float = 1.0,
    peak_multiplier: float = 1.0,
) -> np.ndarray:
    """Compute vectorized economic tariff vulnerability (0..100) matching tariff_risk."""
    n = suff.height
    bill = (
        suff["current_bill_cop"].fill_null(0.0).to_numpy().astype(np.float64) * bill_multiplier
        if "current_bill_cop" in suff.columns
        else np.zeros(n, dtype=np.float64)
    )
    sub_share = (
        np.clip(suff["subsidy_share"].fill_null(0.0).to_numpy().astype(np.float64), 0.0, 1.0)
        if "subsidy_share" in suff.columns
        else np.zeros(n, dtype=np.float64)
    )
    peak_share = (
        np.clip(
            suff["peak_share"].fill_null(0.0).to_numpy().astype(np.float64) * peak_multiplier,
            0.0,
            1.0,
        )
        if "peak_share" in suff.columns
        else np.full(n, 0.20, dtype=np.float64)
    )
    days_overdue = (
        suff["days_overdue"].fill_null(0).to_numpy().astype(np.float64)
        if "days_overdue" in suff.columns
        else np.zeros(n, dtype=np.float64)
    )

    safe_scale = max(1.0, bill_scale)
    overdue_log = np.clip(
        np.log1p(np.maximum(0.0, days_overdue)) / np.log1p(OVERDUE_LOG_REF_DAYS),
        0.0,
        1.0,
    )
    vuln = (
        38.0 * np.clip(bill / safe_scale, 0.0, 1.0)
        + 25.0 * sub_share
        + 20.0 * np.clip(peak_share * 2.0, 0.0, 1.0)
        + 17.0 * overdue_log
    )
    return np.clip(vuln, 0.0, 100.0)


def simulate_el_nino(
    households_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame | None,
    params: dict[str, Any],
    config: ElNinoScenariosConfig,
    payment_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Simulate avoided peak MW (with CI 90%), curve-consistent GWh, and monotonic mora relief."""
    preset = str(params.get("preset", "base"))
    if preset in config.presets and preset != "personalizado":
        p_cfg = config.presets[preset]
        adoption_rate = float(p_cfg.adoption_rate)
        peak_shift_pct = float(p_cfg.peak_shift_pct)
        tariff_increase_pct = float(p_cfg.tariff_increase_pct)
    else:
        adoption_rate = float(params.get("adoption_rate", 0.30))
        peak_shift_pct = float(params.get("peak_shift_pct", 0.22))
        tariff_increase_pct = float(params.get("tariff_increase_pct", 0.15))

    adoption_rate = max(0.0, min(1.0, adoption_rate))
    peak_shift_pct = max(0.0, min(1.0, peak_shift_pct))
    tariff_increase_pct = max(0.0, min(1.0, tariff_increase_pct))
    horizon_months = max(1, int(params.get("horizon_months", config.horizon_months)))

    suff = households_df.filter(pl.col("coverage_status") == "sufficient")
    n_suff = max(1, suff.height)

    if "peak_kw" in suff.columns:
        suff_with_peak = suff.with_columns(pl.col("peak_kw").fill_null(0.0).alias("_hh_peak_kw"))
    elif hourly_profiles_df is not None and not hourly_profiles_df.is_empty():
        peak_by_hh = (
            hourly_profiles_df.filter(pl.col("hour").is_in(config.peak_hours))
            .group_by("household_id")
            .agg(pl.col("household_kwh").mean().alias("_hh_peak_kw"))
        )
        suff_with_peak = suff.join(peak_by_hh, on="household_id", how="left").with_columns(
            pl.col("_hh_peak_kw").fill_null(0.0)
        )
    else:
        suff_with_peak = suff.with_columns(
            (pl.col("monthly_kwh").fill_null(0.0) / 720.0 * 1.45).alias("_hh_peak_kw")
        )

    hh_peak_arr = suff_with_peak["_hh_peak_kw"].fill_null(0.0).to_numpy().astype(np.float64)
    total_peak_kw = float(hh_peak_arr.sum())
    total_monthly_kwh = float(suff["monthly_kwh"].fill_null(0.0).sum())

    peak_set = set(config.peak_hours)
    off_peak_hours = [h for h in range(6, 18) if h not in peak_set]

    if hourly_profiles_df is not None and not hourly_profiles_df.is_empty():
        suff_profiles = hourly_profiles_df.join(
            suff.select("household_id"), on="household_id", how="inner"
        )
        agg_24h = (
            suff_profiles.group_by("hour")
            .agg(pl.col("household_kwh").sum().alias("baseline_kw"))
            .sort("hour")
        )
        hours_col = agg_24h["hour"].to_list()
        vals_col = agg_24h["baseline_kw"].to_list()
        base_vec = np.zeros(24, dtype=np.float64)
        for h_val, b_val in zip(hours_col, vals_col, strict=True):
            if 0 <= int(h_val) < 24:
                base_vec[int(h_val)] = float(b_val)

        hh_peak_sum_df = (
            suff_profiles.filter(pl.col("hour").is_in(config.peak_hours))
            .group_by("household_id")
            .agg(pl.col("household_kwh").sum().alias("_hh_peak_block_kwh"))
        )
        hh_peak_block_arr = (
            suff.select("household_id")
            .join(hh_peak_sum_df, on="household_id", how="left")["_hh_peak_block_kwh"]
            .fill_null(0.0)
            .to_numpy()
            .astype(np.float64)
        )
    else:
        avg_kw = (total_monthly_kwh / 720.0) if total_monthly_kwh > 0 else 0.0
        base_vec = np.array(
            [total_peak_kw if h in peak_set else avg_kw * 0.85 for h in range(24)],
            dtype=np.float64,
        )
        hh_peak_block_arr = hh_peak_arr * float(len(peak_set))

    total_peak_kw_curve = float(sum(base_vec[h] for h in peak_set))
    reallocated_total_kw = total_peak_kw_curve * peak_shift_pct * adoption_rate * 0.65
    valley_add_per_hour = reallocated_total_kw / max(1, len(off_peak_hours))

    flex_vec = base_vec.copy()
    peak_mask = np.array([h in peak_set for h in range(24)], dtype=bool)
    off_peak_mask = np.array([h in off_peak_hours for h in range(24)], dtype=bool)
    flex_vec[peak_mask] = np.maximum(
        0.0, base_vec[peak_mask] * (1.0 - peak_shift_pct * adoption_rate)
    )
    flex_vec[off_peak_mask] = base_vec[off_peak_mask] + valley_add_per_hour

    base_rounded = np.round(base_vec, 3)
    flex_rounded = np.round(flex_vec, 3)
    daily_saved_kwh = max(0.0, float(np.sum(base_rounded - flex_rounded)))

    hourly_curve = [
        {
            "hour": h,
            "hour_label": f"{h:02d}:00",
            "baseline_kw": float(base_rounded[h]),
            "flexible_kw": float(flex_rounded[h]),
        }
        for h in range(24)
    ]

    sample_avoided_peak_mw = round((total_peak_kw * peak_shift_pct * adoption_rate) / 1000.0, 6)
    sample_saved_gwh = round((daily_saved_kwh * 30.0 * horizon_months) / 1_000_000.0, 6)

    scale_factor = float(config.cohort_scale_households) / float(n_suff)
    cohort_avoided_peak_mw = round(sample_avoided_peak_mw * scale_factor, 3)
    cohort_saved_gwh = round(sample_saved_gwh * scale_factor, 3)

    hh_tariff_arr = resolve_effective_tariff_vector(suff, float(config.tariff_cop_per_kwh))
    hh_daily_saved = hh_peak_block_arr * peak_shift_pct * adoption_rate * 0.35
    sample_saved_cop = round(
        float(np.sum(hh_daily_saved * 30.0 * horizon_months * hh_tariff_arr)), 2
    )
    cohort_saved_cop = round(sample_saved_cop * scale_factor, 2)

    creg_meta_arr = (
        suff["creg_meta_daily_kwh"].fill_null(0.0).to_numpy().astype(np.float64)
        if "creg_meta_daily_kwh" in suff.columns
        else np.zeros(suff.height, dtype=np.float64)
    )
    creg_recent_arr = (
        suff["creg_recent_daily_kwh"].fill_null(0.0).to_numpy().astype(np.float64)
        if "creg_recent_daily_kwh" in suff.columns
        else np.zeros(suff.height, dtype=np.float64)
    )
    creg_excess_arr = (
        suff["creg_excess_kwh_month"].fill_null(0.0).to_numpy().astype(np.float64)
        if "creg_excess_kwh_month" in suff.columns
        else np.zeros(suff.height, dtype=np.float64)
    )
    creg_factor_arr = (
        suff["creg_surcharge_factor"].fill_null(1.30).to_numpy().astype(np.float64)
        if "creg_surcharge_factor" in suff.columns
        else np.full(suff.height, 1.30, dtype=np.float64)
    )
    if "creg_band" in suff.columns:
        creg_risk_mask = (suff["creg_band"].fill_null("") == "recargo_gt_110").to_numpy() | (
            creg_excess_arr > 0.0
        )
    else:
        creg_risk_mask = creg_excess_arr > 0.0
    sample_creg_surcharge_households = int(creg_risk_mask.sum())
    cohort_creg_surcharge_households = int(round(sample_creg_surcharge_households * scale_factor))

    base_surcharge_month = creg_excess_arr * hh_tariff_arr * np.maximum(0.0, creg_factor_arr - 1.0)
    post_daily = np.maximum(0.0, creg_recent_arr - hh_daily_saved)
    post_excess_month = np.where(
        creg_meta_arr > 0.0,
        np.maximum(0.0, (post_daily - 1.10 * creg_meta_arr) * 30.0),
        0.0,
    )
    risk_lvl_arr = (
        suff["tariff_risk_level"].fill_null("bajo").to_numpy()
        if "tariff_risk_level" in suff.columns
        else np.full(suff.height, "bajo", dtype=object)
    )
    days_od_arr = (
        suff["days_overdue"].fill_null(0).to_numpy().astype(np.float64)
        if "days_overdue" in suff.columns
        else np.zeros(suff.height, dtype=np.float64)
    )
    oa_cnt_arr = (
        suff["open_arrears_count"].fill_null(0).to_numpy().astype(np.float64)
        if "open_arrears_count" in suff.columns
        else np.zeros(suff.height, dtype=np.float64)
    )
    prepago_eligible = (
        (risk_lvl_arr == "alto")
        | (risk_lvl_arr == "medio")
        | (days_od_arr > MORA_DAYS_THRESHOLD)
        | (oa_cnt_arr > 0.0)
    )
    post_surcharge_month = (
        post_excess_month
        * hh_tariff_arr
        * np.maximum(0.0, creg_factor_arr - 1.0)
        * np.where(prepago_eligible, 1.0 - adoption_rate, 1.0)
    )
    creg_surcharge_cop_avoided = round(
        float(
            np.sum(np.maximum(0.0, base_surcharge_month - post_surcharge_month))
            * horizon_months
            * scale_factor
        ),
        2,
    )

    avoided_peak_mw_ci90, saved_gwh_ci90 = _bootstrap_el_nino_ci90(
        hh_peak_kw=hh_peak_arr,
        hh_peak_block_kwh=hh_peak_block_arr,
        cohort_scale_households=config.cohort_scale_households,
        peak_shift_pct=peak_shift_pct,
        adoption_rate=adoption_rate,
        horizon_months=horizon_months,
        point_mw=cohort_avoided_peak_mw,
        point_gwh=cohort_saved_gwh,
    )

    avg_hh_peak = (total_peak_kw / n_suff) if total_peak_kw > 0 else 0.5
    equivalent_peak_homes = (
        int(round((cohort_avoided_peak_mw * 1000.0) / max(0.2, avg_hh_peak)))
        if cohort_avoided_peak_mw > 0.0
        else 0
    )

    # Monotonic model-backed tariff shock & relief (Logistic & HGB JSON ensembles)
    has_model = bool(
        payment_model
        and payment_model.get("supervised_model_used")
        and (payment_model.get("fold_calibrators") or payment_model.get("hgb_folds"))
        and not suff.is_empty()
    )
    if has_model:
        assert payment_model is not None
        feat_names = list(payment_model["feature_names"])
        bill_scale = float(payment_model.get("bill_scale") or 300_000.0)

        X_base = _build_model_feature_matrix(
            suff, feat_names, bill_scale, bill_multiplier=1.0, trend_delta=0.0
        )
        base_probs = predict_calibrated_probability(payment_model, X_base)

        X_stressed = _build_model_feature_matrix(
            suff,
            feat_names,
            bill_scale,
            bill_multiplier=1.0 + tariff_increase_pct,
            trend_delta=tariff_increase_pct,
        )
        stressed_model_probs = np.maximum(
            base_probs, predict_calibrated_probability(payment_model, X_stressed)
        )

        oa_count = (
            suff["open_arrears_count"].fill_null(0).to_numpy().astype(np.float64)
            if "open_arrears_count" in suff.columns
            else np.zeros(suff.height, dtype=np.float64)
        )
        oa_days = (
            suff["open_arrears_max_days"].fill_null(0).to_numpy().astype(np.float64)
            if "open_arrears_max_days" in suff.columns
            else np.zeros(suff.height, dtype=np.float64)
        )
        arrears_floor = np.where(
            (oa_count > 0) & (oa_days > SEVERE_OPEN_ARREARS_DAYS),
            np.minimum(
                0.92,
                0.38
                + 0.05 * np.minimum(oa_count, 4.0)
                + 0.08 * (np.log1p(oa_days) / np.log1p(365.0)),
            ),
            0.0,
        )
        stressed_probs = np.maximum(stressed_model_probs, arrears_floor)
        stressed_vuln = _compute_vulnerability_vector(
            suff, bill_scale, bill_multiplier=1.0 + tariff_increase_pct
        )
        stressed_score = np.clip(stressed_probs * 70.0 + stressed_vuln * 0.30, 0.0, 100.0)
        stressed_high_mask = (stressed_score >= HIGH_RISK_THRESHOLD_SCORE) | (
            stressed_probs >= MODEL_HIGH_RISK_PROB
        )
        sample_high_risk = int(stressed_high_mask.sum())
        projected_high_risk = int(round(sample_high_risk * scale_factor))

        if adoption_rate <= 0.0 or peak_shift_pct <= 0.0:
            protected_households = 0
        else:
            avg_peak_share = (
                float(suff["peak_share"].fill_null(0.22).mean() or 0.22)
                if "peak_share" in suff.columns
                else 0.22
            )
            bill_relief_frac = min(
                0.45, avg_peak_share * peak_shift_pct * 0.35 + peak_shift_pct * 0.15
            )
            relieved_mult = max(0.5, (1.0 + tariff_increase_pct) * (1.0 - bill_relief_frac))
            relieved_peak_mult = max(0.4, 1.0 - peak_shift_pct * 0.65)
            X_relieved = _build_model_feature_matrix(
                suff,
                feat_names,
                bill_scale,
                bill_multiplier=relieved_mult,
                trend_delta=tariff_increase_pct - bill_relief_frac,
                peak_multiplier=relieved_peak_mult,
            )
            relieved_model_probs = np.minimum(
                stressed_model_probs, predict_calibrated_probability(payment_model, X_relieved)
            )
            relieved_probs = np.maximum(
                relieved_model_probs, arrears_floor * (1.0 - bill_relief_frac * 0.75)
            )
            relieved_vuln = np.minimum(
                stressed_vuln,
                _compute_vulnerability_vector(
                    suff,
                    bill_scale,
                    bill_multiplier=relieved_mult,
                    peak_multiplier=relieved_peak_mult,
                ),
            )
            relieved_score = np.minimum(
                stressed_score,
                np.clip(relieved_probs * 70.0 + relieved_vuln * 0.30, 0.0, 100.0),
            )

            discrete_crossed = float(
                (
                    stressed_high_mask
                    & (relieved_score < HIGH_RISK_THRESHOLD_SCORE)
                    & (relieved_probs < MODEL_HIGH_RISK_PROB)
                ).sum()
            )
            expected_mora_drop = float(
                np.maximum(0.0, stressed_probs - relieved_probs)[stressed_high_mask].sum()
            )
            protected_households = min(
                projected_high_risk,
                int(
                    round(max(discrete_crossed, expected_mora_drop) * adoption_rate * scale_factor)
                ),
            )
    else:
        base_risk = suff["tariff_risk_score"].fill_null(0.0).to_numpy().astype(np.float64)
        stressed_scores = np.clip(base_risk + tariff_increase_pct * 80.0, 0.0, 100.0)
        stressed_high_mask = stressed_scores >= HIGH_RISK_THRESHOLD_SCORE
        sample_high_risk = int(stressed_high_mask.sum())
        projected_high_risk = int(round(sample_high_risk * scale_factor))

        if adoption_rate <= 0.0 or peak_shift_pct <= 0.0:
            protected_households = 0
        else:
            relief_points = peak_shift_pct * 55.0
            relieved_scores = np.clip(stressed_scores - relief_points, 0.0, 100.0)
            discrete_crossed = float(
                (stressed_high_mask & (relieved_scores < HIGH_RISK_THRESHOLD_SCORE)).sum()
            )
            expected_mora_drop = float(
                np.maximum(0.0, (stressed_scores - relieved_scores) / 100.0)[
                    stressed_high_mask
                ].sum()
            )
            protected_households = min(
                projected_high_risk,
                int(
                    round(max(discrete_crossed, expected_mora_drop) * adoption_rate * scale_factor)
                ),
            )

    # Breakdown of avoided peak MW by segment (vectorized, zero .iter_rows())
    if "segment" in suff_with_peak.columns:
        seg_col = pl.col("segment").fill_null("general")
        lbl_col = (
            pl.col("segment_label").fill_null("General")
            if "segment_label" in suff_with_peak.columns
            else seg_col.alias("segment_label")
        )
        seg_agg = (
            suff_with_peak.with_columns(seg_col.alias("_seg"), lbl_col.alias("_seg_label"))
            .group_by("_seg")
            .agg(
                pl.col("_seg_label").first().alias("label"),
                pl.len().alias("households_count"),
                pl.col("_hh_peak_kw").sum().alias("_seg_peak_kw"),
            )
            .sort("_seg_peak_kw", descending=True)
        )
    else:
        seg_agg = pl.DataFrame(
            {
                "_seg": ["general"],
                "label": ["Cohorte residencial"],
                "households_count": [suff.height],
                "_seg_peak_kw": [total_peak_kw],
            }
        )

    seg_names = seg_agg["_seg"].to_list()
    seg_labels = seg_agg["label"].to_list()
    seg_counts = seg_agg["households_count"].to_list()
    seg_peaks = seg_agg["_seg_peak_kw"].fill_null(0.0).to_list()

    segment_contributions = [
        {
            "segment": str(seg_name),
            "label": str(seg_lbl),
            "households_count": int(cnt),
            "avg_peak_kw": round(float(pk) / float(cnt), 2) if int(cnt) > 0 else 0.0,
            "avoided_peak_mw": round(
                (float(pk) * peak_shift_pct * adoption_rate * scale_factor) / 1000.0, 2
            ),
            "share_pct": round((float(pk) / total_peak_kw) * 100.0, 1)
            if total_peak_kw > 0
            else 0.0,
        }
        for seg_name, seg_lbl, cnt, pk in zip(
            seg_names, seg_labels, seg_counts, seg_peaks, strict=True
        )
    ]

    peak_start = f"{min(config.peak_hours):02d}:00"
    peak_end = f"{max(config.peak_hours) + 1:02d}:00"
    xm_start = min(config.peak_hours) + 1
    xm_end = max(config.peak_hours) + 1
    assumptions = [
        (
            f"Ventana punta SIN simulada: {peak_start}–{peak_end} "
            f"(periodos XM {xm_start}–{xm_end}); el perfil individual cubre 24h."
        ),
        (
            f"Horizonte: {horizon_months} meses; adopción: {adoption_rate * 100:.0f}%; "
            "choque Base +15% validado por alza real del CU EPM ene–oct 2026 (+15,4%)."
        ),
        (
            f"Escalamiento lineal desde n={suff.height} medidores hacia "
            f"{config.cohort_scale_households:,} hogares (~8,5% de ~2,9M clientes EPM; "
            f"IC 90% bootstrap B={BOOTSTRAP_REPLICATES} mide varianza y asume representatividad)."
        ),
        (
            "Física 65% traslado a valle diurno (06:00–17:00) / 35% conservación neta "
            "(Brattle/LBNL) y tarifa neta post-subsidio ($770/kWh fallback); sin pico rebote."
        ),
        (
            "CREG 101 120 de 2026: meta = mediana diaria 12m; recargo >110% (+30% subsidiados / "
            "+50% no subsidiados) con exención regulatoria explícita para medidores PREPAGO."
        ),
        (
            "Equivalencia hídrica cadena Nare–Guatapé (XM / EPM / CAC): 4.096 GWh / 1.070,21 Mm³ "
            "= 3,83 GWh/Mm³ (piscina olímpica = 2.500 m³); cifra sistémica orientativa."
        ),
        (
            "Despacho térmico evitado (Resolución UPME 000085 de 2026): 0,607 tCO₂eq/MWh "
            "(margen combinado eficiencia) y 0,21742 tCO₂eq/MWh (factor promedio SIN El Niño 2024)."
        ),
    ]
    hydro_thermal = compute_hydro_thermal_equivalency(cohort_saved_gwh)

    return {
        "preset": preset,
        "sample_households": suff.height,
        "sample_high_risk_households": sample_high_risk,
        "sample_avoided_peak_mw": sample_avoided_peak_mw,
        "sample_saved_gwh": sample_saved_gwh,
        "sample_saved_cop": sample_saved_cop,
        "cohort_scale_households": config.cohort_scale_households,
        "cohort_avoided_peak_mw": cohort_avoided_peak_mw,
        "cohort_saved_gwh": cohort_saved_gwh,
        "cohort_saved_cop": cohort_saved_cop,
        "avoided_peak_mw_ci90": avoided_peak_mw_ci90,
        "saved_gwh_ci90": saved_gwh_ci90,
        "projected_high_risk_households": projected_high_risk,
        "protected_households_from_mora": protected_households,
        "sample_creg_surcharge_households": sample_creg_surcharge_households,
        "cohort_creg_surcharge_households": cohort_creg_surcharge_households,
        "creg_surcharge_cop_avoided": creg_surcharge_cop_avoided,
        "equivalent_peak_homes": equivalent_peak_homes,
        **hydro_thermal,
        "segment_contributions": segment_contributions,
        "peak_hours": list(config.peak_hours),
        "hourly_curve": hourly_curve,
        "assumptions": assumptions,
    }


def build_el_nino_scenarios_rows(
    households_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame | None,
    config: ElNinoScenariosConfig,
    payment_model: dict[str, Any] | None = None,
) -> list[list[Any]]:
    """Build canonical CSV rows for all configured El Niño presets (shared by pipeline & API)."""
    rows: list[list[Any]] = [
        [
            "escenario",
            "tipo_dato",
            "tasa_adopcion",
            "desplazamiento_punta",
            "alza_tarifaria",
            "muestra_hogares",
            "muestra_mw_evitados_punta",
            "muestra_gwh_ahorrados",
            "muestra_cop_ahorrados",
            "cohorte_hogares",
            "cohorte_mw_evitados_punta",
            "cohorte_mw_ci90_inf",
            "cohorte_mw_ci90_sup",
            "cohorte_gwh_ahorrados",
            "cohorte_gwh_ci90_inf",
            "cohorte_gwh_ci90_sup",
            "cohorte_cop_ahorrados",
            "clientes_riesgo_tarifario_alto",
            "hogares_protegidos_mora",
            "muestra_clientes_riesgo_recargo_creg",
            "cohorte_clientes_riesgo_recargo_creg",
            "cohorte_recargo_creg_evitado_cop",
            "hogares_equivalentes_punta",
            "agua_preservada_m3_guatape",
            "piscinas_olimpicas_equiv",
            "co2_evitado_ton_margen_upme",
            "co2_evitado_ton_sin_prom",
        ]
    ]
    for key, preset in config.presets.items():
        sim = simulate_el_nino(
            households_df=households_df,
            hourly_profiles_df=hourly_profiles_df,
            params={
                "preset": key,
                "adoption_rate": preset.adoption_rate,
                "peak_shift_pct": preset.peak_shift_pct,
                "tariff_increase_pct": preset.tariff_increase_pct,
                "horizon_months": config.horizon_months,
            },
            config=config,
            payment_model=payment_model,
        )
        mw_ci = sim.get("avoided_peak_mw_ci90") or {"lower": 0.0, "upper": 0.0}
        gwh_ci = sim.get("saved_gwh_ci90") or {"lower": 0.0, "upper": 0.0}
        rows.append(
            [
                preset.label,
                "Potencial tecnico simulado (no ahorro observado)",
                preset.adoption_rate,
                preset.peak_shift_pct,
                preset.tariff_increase_pct,
                sim["sample_households"],
                sim["sample_avoided_peak_mw"],
                sim["sample_saved_gwh"],
                sim["sample_saved_cop"],
                sim["cohort_scale_households"],
                sim["cohort_avoided_peak_mw"],
                mw_ci["lower"],
                mw_ci["upper"],
                sim["cohort_saved_gwh"],
                gwh_ci["lower"],
                gwh_ci["upper"],
                sim["cohort_saved_cop"],
                sim["projected_high_risk_households"],
                sim["protected_households_from_mora"],
                sim["sample_creg_surcharge_households"],
                sim["cohort_creg_surcharge_households"],
                sim["creg_surcharge_cop_avoided"],
                sim["equivalent_peak_homes"],
                sim["hydro_water_preserved_m3"],
                sim["hydro_olympic_pools_equiv"],
                sim["co2_avoided_tons_marginal"],
                sim["co2_avoided_tons_sin_avg"],
            ]
        )
    return rows


def simulate_household_actions(
    household: dict[str, Any],
    recommendations: list[dict[str, Any]],
    selected_offer_ids: list[str],
    collective_cohort: int = DEFAULT_COLLECTIVE_COHORT,
    payment_model: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Simulate monthly kWh, COP savings, projected ICE gain, and monotonic mora reduction."""
    selected_set = set(selected_offer_ids)
    chosen = [r for r in recommendations if str(r.get("offer_id")) in selected_set]

    monthly_kwh = float(household.get("monthly_kwh") or 0.0)
    current_bill = float(household.get("current_bill_cop") or 0.0)
    base_ice = float(household.get("ice_score") or 0.0)
    base_prob = float(
        household.get("delinquency_probability")
        or (float(household.get("tariff_risk_score") or 0.0) / 100.0)
    )

    scalar_row = {
        k: v for k, v in household.items() if isinstance(v, (int, float, str, bool)) or v is None
    }
    effective_tariff = float(
        resolve_effective_tariff_vector(pl.DataFrame([scalar_row]), DEFAULT_TARIFF_COP_PER_KWH)[0]
    )

    raw_saving_kwh = sum(float(r.get("saving_kwh_month") or 0.0) for r in chosen)
    raw_saving_cop = sum(float(r.get("saving_cop_month") or 0.0) for r in chosen)
    if monthly_kwh > 0 and chosen:
        remaining_frac = 1.0
        for r in chosen:
            r_kwh = max(0.0, float(r.get("saving_kwh_month") or 0.0))
            frac_i = min(MAX_HOUSEHOLD_SAVING_RATIO, r_kwh / monthly_kwh)
            remaining_frac *= 1.0 - frac_i
        eff_frac = min(MAX_HOUSEHOLD_SAVING_RATIO, 1.0 - remaining_frac)
        saving_kwh = round(monthly_kwh * eff_frac, 2)
    else:
        saving_kwh = 0.0

    bill_cap = current_bill * MAX_HOUSEHOLD_SAVING_RATIO if current_bill > 0 else float("inf")
    if raw_saving_kwh > 0 and saving_kwh < raw_saving_kwh:
        scale_down = saving_kwh / raw_saving_kwh
        saving_cop = round(min(raw_saving_cop * scale_down, bill_cap), 2)
    elif raw_saving_cop > 0:
        saving_cop = round(min(raw_saving_cop, bill_cap), 2)
    else:
        saving_cop = round(min(saving_kwh * effective_tariff, bill_cap), 2)

    new_bill = round(max(0.0, current_bill - saving_cop), 2)
    peak_reduction_kw = round(sum(float(r.get("peak_reduction_kw") or 0.0) for r in chosen), 4)
    collective_mw = round((peak_reduction_kw * collective_cohort) / 1000.0, 2)

    ice_gain = sum(float(r.get("projected_ice_delta") or 2.2) for r in chosen) * 0.85
    projected_ice = round(min(100.0, base_ice + ice_gain), 1) if chosen else round(base_ice, 1)

    relief_ratio = (saving_cop / current_bill) if current_bill > 0 else 0.0
    has_model = bool(
        chosen
        and payment_model
        and payment_model.get("supervised_model_used")
        and (payment_model.get("fold_calibrators") or payment_model.get("hgb_folds"))
    )
    if has_model:
        assert payment_model is not None
        hh_peak = float(household.get("peak_kw") or 0.5)
        peak_red_frac = min(0.55, peak_reduction_kw / max(0.2, hh_peak))
        base_scalars = {
            k: v for k, v in household.items() if isinstance(v, (int, float, str, bool))
        }
        feat_names = list(payment_model["feature_names"])
        bill_scale = float(payment_model.get("bill_scale") or 300_000.0)

        X_base = _build_model_feature_matrix(pl.DataFrame([base_scalars]), feat_names, bill_scale)
        X_new = _build_model_feature_matrix(
            pl.DataFrame([{**base_scalars, "current_bill_cop": new_bill}]),
            feat_names,
            bill_scale,
            bill_multiplier=1.0,
            trend_delta=-relief_ratio,
            peak_multiplier=max(0.45, 1.0 - peak_red_frac),
        )
        p_base_model = float(predict_calibrated_probability(payment_model, X_base)[0])
        p_new_model = float(predict_calibrated_probability(payment_model, X_new)[0])
        delta_prob = max(0.0, p_base_model - p_new_model)
        # Scale smoothly from observed household base_prob while staying monotonic in relief
        heuristic_drop = base_prob * min(0.45, 0.85 * relief_ratio + 0.15 * peak_red_frac)
        projected_prob = round(
            max(0.01, base_prob - max(delta_prob, heuristic_drop if relief_ratio > 0 else 0.0)),
            4,
        )
    else:
        projected_prob = (
            round(max(0.01, base_prob * max(0.45, 1.0 - 1.3 * relief_ratio)), 4)
            if chosen
            else round(min(0.99, max(0.0, base_prob)), 4)
        )

    return {
        "household_id": str(household["household_id"]),
        "selected_offer_ids": [str(r["offer_id"]) for r in chosen],
        "saving_kwh_month": saving_kwh,
        "saving_cop_month": saving_cop,
        "new_estimated_bill_cop": new_bill,
        "peak_reduction_kw": peak_reduction_kw,
        "collective_mw_if_adopted": collective_mw,
        "projected_ice_score": projected_ice,
        "projected_delinquency_probability": projected_prob,
    }
