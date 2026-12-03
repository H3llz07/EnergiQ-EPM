"""AMI feature engineering: normalized 24h curve, daily volatility, and MAD anomalies."""

from dataclasses import dataclass

import polars as pl

MIN_SUFFICIENT_HOURS = 72
MAD_SIGMA_FACTOR = 1.4826
IQR_SIGMA_FACTOR = 0.7413
MAD_ANOMALY_THRESHOLD = 4.0
MAD_SCALE_REL_FLOOR = 0.10
MAD_SCALE_EXP_REF_KW = 0.15
MAD_SCALE_ABS_FLOOR_KW = 0.02
MIN_ABS_DEV_POS_KW = 0.15
MIN_ABS_DEV_NEG_KW = 0.08
SOLAR_MIDDAY_MIN_HOUR = 9
SOLAR_MIDDAY_MAX_HOUR = 16
SOLAR_NET_ZERO_MEDIAN_KW = 0.02
SOLAR_MIDDAY_MIN_DEV_KW = 0.25
MAD_EPSILON = 1e-9
HOUR_RECURRENCE_MIN_RATE = 0.05
HOUR_RECURRENCE_MIN_COUNT_LONG = 5
HOUR_RECURRENCE_MIN_COUNT_SHORT = 3
MAX_CHRONIC_ANOMALY_HOURS = 4
CREG_MIN_DAY_HOURS = 20
CREG_MIN_FULL_DAYS = 3
CREG_MIN_MONTH_DAYS = 10
CREG_VACANCY_RATIO_PCT = 20.0
CREG_MIN_ACTIVE_DAILY_KWH = 0.25
CREG_MIN_ACTIVE_DAYS_30D = 15
PROSUMER_EXPORT_THRESHOLD = 0.05
MIN_APPARENT_KVA_FOR_PF = 0.02
HOURS_PER_MONTH = 720.0
NIGHT_HOURS = (0, 1, 2, 3, 4, 5)


def _apply_mad_anomaly_scoring(
    lf: pl.LazyFrame,
    entity_keys: list[str],
    *,
    has_solar_column: bool,
) -> pl.LazyFrame:
    """Apply seasonal/regime-aware hybrid MAD/IQR scoring with physical and solar floors."""
    q_keys = [*entity_keys, "quarter_bucket", "is_weekend", "hour"]
    r_keys = [*entity_keys, "is_weekend", "hour"]
    h_keys = [*entity_keys, "hour"]

    solar_home_expr = (
        (pl.col("solar_export_kwh").sum().over(entity_keys) > 0.0)
        if has_solar_column
        else pl.lit(False)
    )

    return (
        lf.with_columns(
            pl.len().over(q_keys).alias("_q_n"),
            pl.col("active_kwh").median().over(q_keys).alias("_q_med"),
            (
                pl.col("active_kwh").quantile(0.75, interpolation="linear").over(q_keys)
                - pl.col("active_kwh").quantile(0.25, interpolation="linear").over(q_keys)
            ).alias("_q_iqr"),
            pl.len().over(r_keys).alias("_r_n"),
            pl.col("active_kwh").median().over(r_keys).alias("_r_med"),
            (
                pl.col("active_kwh").quantile(0.75, interpolation="linear").over(r_keys)
                - pl.col("active_kwh").quantile(0.25, interpolation="linear").over(r_keys)
            ).alias("_r_iqr"),
            pl.col("active_kwh").median().over(h_keys).alias("_h_med"),
            (
                pl.col("active_kwh").quantile(0.75, interpolation="linear").over(h_keys)
                - pl.col("active_kwh").quantile(0.25, interpolation="linear").over(h_keys)
            ).alias("_h_iqr"),
            pl.col("active_kwh")
            .quantile(0.75, interpolation="linear")
            .over(entity_keys)
            .fill_null(0.0)
            .alias("_hh_p75_kw"),
            solar_home_expr.alias("_is_solar_home"),
        )
        .with_columns(
            pl.when(pl.col("_q_n") >= 4)
            .then(pl.col("_q_med"))
            .when(pl.col("_r_n") >= 2)
            .then(pl.col("_r_med"))
            .otherwise(pl.col("_h_med"))
            .alias("expected_kwh"),
            pl.when(pl.col("_q_n") >= 4)
            .then(pl.col("_q_iqr"))
            .when(pl.col("_r_n") >= 2)
            .then(pl.col("_r_iqr"))
            .otherwise(pl.col("_h_iqr"))
            .fill_null(0.0)
            .alias("_iqr_kwh"),
        )
        .with_columns(
            (pl.col("active_kwh") - pl.col("expected_kwh")).alias("_signed_dev"),
            (pl.col("active_kwh") - pl.col("expected_kwh")).abs().alias("_abs_dev"),
            (
                pl.col("_is_solar_home")
                & pl.col("hour").is_between(SOLAR_MIDDAY_MIN_HOUR, SOLAR_MIDDAY_MAX_HOUR)
                & (pl.col("expected_kwh") <= SOLAR_NET_ZERO_MEDIAN_KW)
            ).alias("_is_solar_midday_net_zero"),
        )
        .with_columns(
            pl.when(pl.col("_q_n") >= 4)
            .then(pl.col("_abs_dev").median().over(q_keys))
            .when(pl.col("_r_n") >= 2)
            .then(pl.col("_abs_dev").median().over(r_keys))
            .otherwise(pl.col("_abs_dev").median().over(h_keys))
            .alias("mad_kwh")
        )
        .with_columns(
            pl.when(pl.col("_is_solar_midday_net_zero") & (pl.col("_signed_dev") > 0.0))
            .then(
                pl.max_horizontal(
                    MAD_SIGMA_FACTOR * pl.col("mad_kwh"),
                    IQR_SIGMA_FACTOR * pl.col("_iqr_kwh"),
                    0.25 * pl.col("_hh_p75_kw"),
                    pl.lit(0.06),
                )
            )
            .otherwise(
                pl.max_horizontal(
                    MAD_SIGMA_FACTOR * pl.col("mad_kwh"),
                    IQR_SIGMA_FACTOR * pl.col("_iqr_kwh"),
                    MAD_SCALE_REL_FLOOR
                    * pl.max_horizontal(pl.col("expected_kwh"), pl.lit(MAD_SCALE_EXP_REF_KW)),
                    pl.lit(MAD_SCALE_ABS_FLOOR_KW),
                )
            )
            .alias("_robust_scale")
        )
        .with_columns(
            (pl.col("_signed_dev") / pl.col("_robust_scale")).alias("z_score"),
            pl.when(pl.col("_signed_dev") < 0.0)
            .then(pl.lit(MIN_ABS_DEV_NEG_KW))
            .when(pl.col("_is_solar_midday_net_zero"))
            .then(pl.max_horizontal(pl.lit(SOLAR_MIDDAY_MIN_DEV_KW), 0.75 * pl.col("_hh_p75_kw")))
            .otherwise(pl.max_horizontal(pl.lit(MIN_ABS_DEV_POS_KW), 0.50 * pl.col("_hh_p75_kw")))
            .alias("_min_physical_dev"),
        )
        .with_columns(
            (
                (pl.col("z_score").abs() > MAD_ANOMALY_THRESHOLD)
                & (pl.col("_abs_dev") >= pl.col("_min_physical_dev"))
            ).alias("is_anomaly_reading")
        )
        .drop(
            [
                "_q_n",
                "_q_med",
                "_q_iqr",
                "_r_n",
                "_r_med",
                "_r_iqr",
                "_h_med",
                "_h_iqr",
                "_iqr_kwh",
                "_hh_p75_kw",
                "_is_solar_home",
                "_signed_dev",
                "_abs_dev",
                "_is_solar_midday_net_zero",
                "_robust_scale",
                "_min_physical_dev",
            ]
        )
    )


@dataclass(frozen=True)
class AmiFeaturesResult:
    household_features: pl.DataFrame
    hourly_profiles: pl.DataFrame
    anomaly_events: pl.DataFrame
    has_power_quality: bool
    temporal_coverage_days: int


def extract_ami_features(
    ami_frame: pl.LazyFrame | pl.DataFrame,
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
    billing_df: pl.DataFrame | None = None,
) -> AmiFeaturesResult:
    """Extract size-invariant AMI features, 24h profiles, and regime-aware MAD anomalies."""
    lf = ami_frame.lazy() if isinstance(ami_frame, pl.DataFrame) else ami_frame
    cols = set(lf.collect_schema().names())
    has_reactive = "reactive_kwh" in cols
    has_voltage = "voltage_v" in cols
    has_power_quality = has_reactive or has_voltage

    peak_list = list(peak_hours)
    night_list = list(NIGHT_HOURS)
    extra_export = (
        pl.col("export_kwh").fill_null(0.0).clip(lower_bound=0.0)
        if "export_kwh" in cols
        else pl.lit(0.0)
    )
    pre_extracted_export = (
        pl.col("solar_export_kwh").fill_null(0.0).clip(lower_bound=0.0)
        if "solar_export_kwh" in cols
        else pl.lit(0.0)
    )
    neg_active_export = (-pl.col("active_kwh").fill_null(0.0)).clip(lower_bound=0.0)
    export_expr = pl.max_horizontal(pre_extracted_export, neg_active_export + extra_export)

    enriched = (
        lf.filter(pl.col("active_kwh").is_not_null())
        .with_columns(
            pl.col("timestamp").dt.hour().cast(pl.Int32).alias("hour"),
            pl.col("timestamp").dt.date().alias("date"),
            pl.col("timestamp").dt.quarter().cast(pl.Int32).alias("quarter_bucket"),
            (pl.col("timestamp").dt.weekday() >= 6).alias("is_weekend"),
            pl.col("active_kwh").clip(lower_bound=0.0).alias("active_kwh"),
            export_expr.alias("solar_export_kwh"),
        )
        .with_columns((pl.col("active_kwh") + pl.col("solar_export_kwh")).alias("bidir_active_kwh"))
    )

    # 1. Seasonal quarterly + regime-aware MAD via shared Polars window expressions
    scored = _apply_mad_anomaly_scoring(
        enriched,
        ["household_id"],
        has_solar_column=True,
    ).collect()

    if scored.is_empty():
        empty_features = pl.DataFrame(
            schema={
                "household_id": pl.String,
                "hours_observed": pl.Int64,
                "days_observed": pl.Int64,
                "coverage_status": pl.String,
                "total_kwh": pl.Float64,
                "monthly_kwh": pl.Float64,
                "peak_share": pl.Float64,
                "load_factor": pl.Float64,
                "night_base_ratio": pl.Float64,
                "night_p10_kwh": pl.Float64,
                "volatility_cv": pl.Float64,
                "anomaly_count": pl.Int64,
                "anomaly_rate": pl.Float64,
                "power_factor_mean": pl.Float64,
                "voltage_deviation_pct": pl.Float64,
                "voltage_outage_hours": pl.Int64,
                "reactive_ex_kwh": pl.Float64,
                "solar_export_kwh": pl.Float64,
                "solar_export_share": pl.Float64,
                "short_spike_intensity": pl.Float64,
                "reactive_intensity": pl.Float64,
                "personal_peak_hour": pl.Int32,
                "personal_peak_kw": pl.Float64,
                "personal_peak_share": pl.Float64,
                "daytime_share": pl.Float64,
                "peak_regime": pl.String,
                "creg_meta_daily_kwh": pl.Float64,
                "creg_recent_daily_kwh": pl.Float64,
                "creg_ratio_pct": pl.Float64,
                "creg_band": pl.String,
                "creg_excess_kwh_month": pl.Float64,
                "creg_surcharge_factor": pl.Float64,
            }
        )
        empty_profiles = pl.DataFrame(
            schema={
                "household_id": pl.String,
                "hour": pl.Int32,
                "household_kwh": pl.Float64,
                "normalized_share": pl.Float64,
                "is_anomaly": pl.Boolean,
            }
        )
        empty_events = pl.DataFrame(
            schema={
                "household_id": pl.String,
                "timestamp": pl.String,
                "hour": pl.Int32,
                "observed_kwh": pl.Float64,
                "expected_kwh": pl.Float64,
                "z_score": pl.Float64,
                "reason": pl.String,
            }
        )
        return AmiFeaturesResult(
            household_features=empty_features,
            hourly_profiles=empty_profiles,
            anomaly_events=empty_events,
            has_power_quality=has_power_quality,
            temporal_coverage_days=0,
        )

    temporal_coverage_days = int(scored["date"].n_unique())

    # 2. Extract anomaly events table ordered by severity (|z_score| desc, timestamp desc)
    anomaly_events = (
        scored.filter(pl.col("is_anomaly_reading"))
        .with_columns(pl.col("z_score").abs().alias("_abs_z"))
        .select(
            pl.col("household_id"),
            pl.col("timestamp").dt.strftime("%Y-%m-%dT%H:%M:%S").alias("timestamp"),
            pl.col("hour"),
            pl.col("active_kwh").round(4).alias("observed_kwh"),
            pl.col("expected_kwh").round(4).alias("expected_kwh"),
            pl.col("z_score").round(2).alias("z_score"),
            pl.when(pl.col("z_score") > 0)
            .then(pl.lit("Pico anómalo de consumo horario por encima de la mediana robusta (MAD)"))
            .otherwise(pl.lit("Caída anómala de consumo horario respecto al patrón habitual (MAD)"))
            .alias("reason"),
            pl.col("_abs_z"),
        )
        .sort(
            ["household_id", "_abs_z", "timestamp"],
            descending=[False, True, True],
        )
        .drop("_abs_z")
    )

    # 3. 24-hour profiles guaranteed across hours 0..23 with capped chronic anomaly markers
    hh_days = scored.group_by("household_id").agg(pl.col("date").n_unique().alias("_hh_days"))
    households = scored.select("household_id").unique().sort("household_id")
    hours_grid = pl.DataFrame({"hour": list(range(24))}, schema={"hour": pl.Int32})
    full_grid = households.join(hours_grid, how="cross")

    raw_hourly = (
        scored.group_by(["household_id", "hour"])
        .agg(
            pl.col("active_kwh").mean().alias("household_kwh"),
            pl.col("is_anomaly_reading").mean().fill_null(0.0).alias("_anom_rate"),
            pl.col("is_anomaly_reading").sum().cast(pl.Int64).alias("_anom_cnt"),
        )
        .join(hh_days, on="household_id", how="left")
        .with_columns(
            pl.when(pl.col("_hh_days") >= 60)
            .then(pl.lit(HOUR_RECURRENCE_MIN_COUNT_LONG))
            .otherwise(pl.lit(HOUR_RECURRENCE_MIN_COUNT_SHORT))
            .alias("_min_cnt")
        )
        .with_columns(
            (
                (pl.col("_anom_rate") >= HOUR_RECURRENCE_MIN_RATE)
                & (pl.col("_anom_cnt") >= pl.col("_min_cnt"))
            ).alias("_cand_anom")
        )
        .sort(
            ["household_id", "_anom_rate", "_anom_cnt", "hour"],
            descending=[False, True, True, False],
        )
        .with_columns(
            (
                pl.col("_cand_anom")
                & (
                    pl.col("_cand_anom").cast(pl.Int64).cum_sum().over("household_id")
                    <= MAX_CHRONIC_ANOMALY_HOURS
                )
            ).alias("is_anomaly")
        )
        .select("household_id", "hour", "household_kwh", "is_anomaly")
    )

    hourly_profiles = (
        full_grid.join(raw_hourly, on=["household_id", "hour"], how="left")
        .with_columns(
            pl.col("household_kwh").fill_null(0.0),
            pl.col("is_anomaly").fill_null(False),
        )
        .with_columns(pl.col("household_kwh").sum().over("household_id").alias("_curve_sum"))
        .with_columns(
            pl.when(pl.col("_curve_sum") > 0.0)
            .then(pl.col("household_kwh") / pl.col("_curve_sum"))
            .otherwise(0.0)
            .alias("normalized_share")
        )
        .drop("_curve_sum")
        .sort(["household_id", "hour"])
    )

    # 4. Daily totals for true day-to-day volatility (not raw hourly CV) and CREG 101 120
    daily_totals = (
        scored.sort(["household_id", "timestamp"])
        .group_by(["household_id", "date"], maintain_order=True)
        .agg(
            pl.col("active_kwh").sum().alias("_daily_kwh"),
            pl.len().alias("_hours_in_day"),
        )
        .sort(["household_id", "date"])
    )
    daily_stats = daily_totals.group_by("household_id", maintain_order=True).agg(
        pl.col("_daily_kwh").mean().fill_null(0.0).alias("_daily_mean"),
        pl.col("_daily_kwh").std().fill_null(0.0).alias("_daily_std"),
    )

    # 4a. Full 24h spectrum metrics from guaranteed 0..23 hourly_profiles
    peak_hour_df = (
        hourly_profiles.sort(
            ["household_id", "household_kwh", "hour"],
            descending=[False, True, False],
        )
        .group_by("household_id", maintain_order=True)
        .first()
        .select(
            pl.col("household_id"),
            pl.when(pl.col("household_kwh") > 0.0)
            .then(pl.col("hour"))
            .otherwise(0)
            .cast(pl.Int32)
            .alias("personal_peak_hour"),
            pl.col("household_kwh").round(4).alias("personal_peak_kw"),
        )
    )
    spectrum_24h = (
        hourly_profiles.join(peak_hour_df, on="household_id", how="left")
        .with_columns(
            (((pl.col("hour") - pl.col("personal_peak_hour")) % 24).is_in([0, 1, 23])).alias(
                "_in_personal_3h"
            ),
            pl.col("hour").is_between(6, 17).alias("_in_daytime"),
        )
        .group_by("household_id")
        .agg(
            pl.col("personal_peak_hour").first().alias("personal_peak_hour"),
            pl.col("personal_peak_kw").first().alias("personal_peak_kw"),
            pl.col("normalized_share")
            .filter(pl.col("_in_personal_3h"))
            .sum()
            .fill_null(0.0)
            .clip(0.0, 1.0)
            .alias("personal_peak_share"),
            pl.col("normalized_share")
            .filter(pl.col("_in_daytime"))
            .sum()
            .fill_null(0.0)
            .clip(0.0, 1.0)
            .alias("daytime_share"),
        )
        .with_columns(
            pl.when(pl.col("personal_peak_hour").is_in(peak_list))
            .then(pl.lit("punta_sin"))
            .when(pl.col("personal_peak_hour").is_between(0, 5))
            .then(pl.lit("madrugada"))
            .when(pl.col("personal_peak_hour").is_between(6, 11))
            .then(pl.lit("manana"))
            .when(pl.col("personal_peak_hour").is_between(12, 17))
            .then(pl.lit("tarde"))
            .otherwise(pl.lit("noche_tardia"))
            .alias("peak_regime")
        )
    )

    # 4b. CREG 101 120 de 2026: full-day filter (>=20h), lag-safe 12m baseline, vacancy guard
    creg_daily = (
        daily_totals.with_columns(
            (pl.col("_hours_in_day") >= CREG_MIN_DAY_HOURS)
            .sum()
            .over("household_id")
            .alias("_full_days_cnt")
        )
        .filter(
            (pl.col("_full_days_cnt") < CREG_MIN_FULL_DAYS)
            | (pl.col("_hours_in_day") >= CREG_MIN_DAY_HOURS)
        )
        .drop("_full_days_cnt")
        .with_columns(pl.col("date").max().over("household_id").alias("_max_date"))
    )

    prior_monthly = (
        creg_daily.filter(pl.col("date") < (pl.col("_max_date") - pl.duration(days=29)))
        .with_columns(pl.col("date").dt.strftime("%Y-%m").alias("_ym"))
        .group_by(["household_id", "_ym"], maintain_order=True)
        .agg(
            pl.col("_daily_kwh").mean().alias("_ym_daily_kwh"),
            pl.len().alias("_ym_days"),
        )
        .filter(pl.col("_ym_days") >= CREG_MIN_MONTH_DAYS)
        .sort(["household_id", "_ym"], descending=[False, True])
        .with_columns(pl.int_range(pl.len()).over("household_id").alias("_ym_rank"))
        .filter(pl.col("_ym_rank") < 12)
        .group_by("household_id", maintain_order=True)
        .agg(pl.col("_ym_daily_kwh").median().alias("_hist_meta_daily_kwh"))
    )
    fallback_monthly = (
        creg_daily.with_columns(pl.col("date").dt.strftime("%Y-%m").alias("_ym"))
        .group_by(["household_id", "_ym"], maintain_order=True)
        .agg(pl.col("_daily_kwh").mean().alias("_ym_daily_kwh"))
        .sort(["household_id", "_ym"], descending=[False, True])
        .with_columns(pl.int_range(pl.len()).over("household_id").alias("_ym_rank"))
        .filter(pl.col("_ym_rank") < 12)
        .group_by("household_id", maintain_order=True)
        .agg(pl.col("_ym_daily_kwh").median().fill_null(0.0).alias("_fallback_meta_daily_kwh"))
    )
    recent_30d = (
        creg_daily.filter(pl.col("date") >= (pl.col("_max_date") - pl.duration(days=29)))
        .group_by("household_id", maintain_order=True)
        .agg(
            pl.col("_daily_kwh").mean().fill_null(0.0).alias("creg_recent_daily_kwh"),
            pl.len().alias("_days_in_30d"),
            (pl.col("_daily_kwh") >= CREG_MIN_ACTIVE_DAILY_KWH).sum().alias("_active_days_30d"),
        )
    )
    creg_stats = (
        fallback_monthly.join(prior_monthly, on="household_id", how="left")
        .join(recent_30d, on="household_id", how="left")
        .with_columns(
            pl.coalesce([pl.col("_hist_meta_daily_kwh"), pl.col("_fallback_meta_daily_kwh")])
            .fill_null(0.0)
            .round(4)
            .alias("creg_meta_daily_kwh"),
            pl.col("creg_recent_daily_kwh").fill_null(0.0).round(4),
            pl.col("_days_in_30d").fill_null(0),
            pl.col("_active_days_30d").fill_null(0),
        )
        .with_columns(
            pl.when(pl.col("creg_meta_daily_kwh") > 0.0)
            .then(((pl.col("creg_recent_daily_kwh") / pl.col("creg_meta_daily_kwh")) * 100.0))
            .otherwise(0.0)
            .round(2)
            .alias("creg_ratio_pct"),
        )
        .with_columns(
            (
                (pl.col("creg_meta_daily_kwh") > 0.0)
                & (
                    (pl.col("creg_ratio_pct") < CREG_VACANCY_RATIO_PCT)
                    | (
                        (pl.col("_days_in_30d") >= 20)
                        & (pl.col("_active_days_30d") < CREG_MIN_ACTIVE_DAYS_30D)
                    )
                )
            ).alias("_is_low_occupancy")
        )
        .with_columns(
            pl.when(pl.col("_is_low_occupancy"))
            .then(pl.lit("baja_ocupacion"))
            .when((pl.col("creg_meta_daily_kwh") > 0.0) & (pl.col("creg_ratio_pct") < 90.0))
            .then(pl.lit("credito_lt_90"))
            .when((pl.col("creg_meta_daily_kwh") > 0.0) & (pl.col("creg_ratio_pct") > 110.0))
            .then(pl.lit("recargo_gt_110"))
            .otherwise(pl.lit("neutral_90_110"))
            .alias("creg_band"),
            pl.when((pl.col("creg_meta_daily_kwh") > 0.0) & ~pl.col("_is_low_occupancy"))
            .then(
                pl.max_horizontal(
                    pl.lit(0.0),
                    (pl.col("creg_recent_daily_kwh") - 1.10 * pl.col("creg_meta_daily_kwh")) * 30.0,
                )
            )
            .otherwise(0.0)
            .round(2)
            .alias("creg_excess_kwh_month"),
        )
        .select(
            "household_id",
            "creg_meta_daily_kwh",
            "creg_recent_daily_kwh",
            "creg_ratio_pct",
            "creg_band",
            "creg_excess_kwh_month",
        )
    )
    if (
        billing_df is not None
        and not billing_df.is_empty()
        and {"household_id", "subsidy_cop"}.issubset(set(billing_df.columns))
    ):
        sub_df = billing_df.group_by("household_id").agg(
            pl.when(pl.col("subsidy_cop").fill_null(0.0).max() > 0.0)
            .then(1.30)
            .otherwise(1.50)
            .alias("creg_surcharge_factor")
        )
        creg_stats = creg_stats.join(sub_df, on="household_id", how="left").with_columns(
            pl.col("creg_surcharge_factor").fill_null(1.30)
        )
    else:
        creg_stats = creg_stats.with_columns(pl.lit(1.30).alias("creg_surcharge_factor"))

    if has_voltage:
        pos_v = pl.when(pl.col("voltage_v") > 0.0).then(pl.col("voltage_v")).otherwise(None)
        med_v = pos_v.median().over("household_id")
        scored = scored.with_columns(
            pos_v.alias("_valid_v"),
            pl.when(med_v > 225.0)
            .then(240.0)
            .when(med_v > 170.0)
            .then(220.0)
            .otherwise(120.0)
            .alias("_nominal_v"),
        )

    # 5. Per-household aggregated features
    agg_exprs: list[pl.Expr] = [
        pl.len().alias("hours_observed"),
        pl.col("date").n_unique().alias("days_observed"),
        pl.col("active_kwh").sum().alias("total_kwh"),
        pl.col("solar_export_kwh").sum().alias("solar_export_kwh"),
        (
            pl.col("reactive_ex_kwh").fill_null(0.0).clip(lower_bound=0.0).sum()
            if "reactive_ex_kwh" in cols
            else pl.lit(0.0)
        ).alias("reactive_ex_kwh"),
        pl.col("active_kwh").mean().alias("_mean_kwh"),
        pl.col("active_kwh").median().fill_null(0.0).alias("_median_kwh"),
        pl.col("active_kwh")
        .quantile(0.95, interpolation="linear")
        .fill_null(0.0)
        .alias("_p95_kwh"),
        pl.col("active_kwh").max().alias("_max_kwh"),
        pl.col("active_kwh")
        .filter(pl.col("hour").is_in(peak_list))
        .sum()
        .fill_null(0.0)
        .alias("_peak_kwh"),
        pl.col("active_kwh")
        .filter(pl.col("hour").is_in(night_list))
        .quantile(0.10, interpolation="linear")
        .fill_null(0.0)
        .alias("night_p10_kwh"),
        pl.col("bidir_active_kwh").sum().alias("_bidir_total_kwh"),
        pl.col("bidir_active_kwh").mean().alias("_bidir_mean_kwh"),
        pl.col("bidir_active_kwh").max().alias("_bidir_max_kwh"),
        pl.col("bidir_active_kwh")
        .filter(pl.col("hour").is_in(peak_list))
        .sum()
        .fill_null(0.0)
        .alias("_bidir_peak_kwh"),
        pl.col("is_anomaly_reading").sum().cast(pl.Int64).alias("anomaly_count"),
        (pl.col("is_anomaly_reading") & (pl.col("z_score") > 0.0))
        .sum()
        .cast(pl.Int64)
        .alias("_pos_anomaly_count"),
    ]

    if has_reactive:
        apparent_expr = (
            pl.col("bidir_active_kwh").pow(2) + pl.col("reactive_kwh").fill_null(0.0).pow(2)
        ).sqrt()
        pf_expr = (
            pl.when(apparent_expr > MIN_APPARENT_KVA_FOR_PF)
            .then((pl.col("bidir_active_kwh") / apparent_expr).clip(0.0, 1.0))
            .otherwise(None)
        )
        agg_exprs.append(pf_expr.mean().alias("power_factor_mean"))
    else:
        agg_exprs.append(pl.lit(None, dtype=pl.Float64).alias("power_factor_mean"))

    if has_voltage:
        v_dev_expr = (
            pl.when(pl.col("_valid_v").is_not_null())
            .then(
                ((pl.col("_valid_v") - pl.col("_nominal_v")).abs() / pl.col("_nominal_v")) * 100.0
            )
            .otherwise(None)
        )
        agg_exprs.append(v_dev_expr.mean().alias("voltage_deviation_pct"))
        agg_exprs.append(
            pl.col("_valid_v").is_null().sum().cast(pl.Int64).alias("voltage_outage_hours")
        )
    else:
        agg_exprs.append(pl.lit(None, dtype=pl.Float64).alias("voltage_deviation_pct"))
        agg_exprs.append(pl.lit(0, dtype=pl.Int64).alias("voltage_outage_hours"))

    household_features = (
        scored.group_by("household_id")
        .agg(agg_exprs)
        .join(daily_stats, on="household_id", how="left")
        .join(spectrum_24h, on="household_id", how="left")
        .join(creg_stats, on="household_id", how="left")
        .with_columns(
            pl.when((pl.col("total_kwh") + pl.col("solar_export_kwh")) > 0.0)
            .then(
                (
                    pl.col("solar_export_kwh") / (pl.col("total_kwh") + pl.col("solar_export_kwh"))
                ).clip(0.0, 1.0)
            )
            .otherwise(0.0)
            .alias("solar_export_share"),
        )
        .with_columns(
            (pl.col("solar_export_share") > PROSUMER_EXPORT_THRESHOLD).alias("_is_prosumer"),
        )
        .with_columns(
            pl.when(
                (pl.col("hours_observed") >= MIN_SUFFICIENT_HOURS) & (pl.col("total_kwh") > 0.0)
            )
            .then(pl.lit("sufficient"))
            .otherwise(pl.lit("insufficient"))
            .alias("coverage_status"),
            pl.when(pl.col("total_kwh") > 0.0)
            .then(pl.col("_mean_kwh") * HOURS_PER_MONTH)
            .otherwise(0.0)
            .alias("monthly_kwh"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_total_kwh") > 0.0))
            .then((pl.col("_bidir_peak_kwh") / pl.col("_bidir_total_kwh")).clip(0.0, 1.0))
            .when(pl.col("total_kwh") > 0.0)
            .then((pl.col("_peak_kwh") / pl.col("total_kwh")).clip(0.0, 1.0))
            .otherwise(0.0)
            .alias("peak_share"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_max_kwh") > 0.0))
            .then((pl.col("_bidir_mean_kwh") / pl.col("_bidir_max_kwh")).clip(0.0, 1.0))
            .when(pl.col("_max_kwh") > 0.0)
            .then((pl.col("_mean_kwh") / pl.col("_max_kwh")).clip(0.0, 1.0))
            .otherwise(0.0)
            .alias("load_factor"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_mean_kwh") > 0.0))
            .then((pl.col("night_p10_kwh") / pl.col("_bidir_mean_kwh")).clip(lower_bound=0.0))
            .when(pl.col("_mean_kwh") > 0.0)
            .then((pl.col("night_p10_kwh") / pl.col("_mean_kwh")).clip(lower_bound=0.0))
            .otherwise(0.0)
            .alias("night_base_ratio"),
            pl.when((pl.col("_daily_mean") > 0.0) & (pl.col("days_observed") >= 2))
            .then((pl.col("_daily_std") / pl.col("_daily_mean")).clip(lower_bound=0.0))
            .otherwise(0.0)
            .alias("volatility_cv"),
            pl.when(pl.col("hours_observed") > 0)
            .then(pl.col("anomaly_count") / pl.col("hours_observed"))
            .otherwise(0.0)
            .alias("anomaly_rate"),
            pl.when(pl.col("hours_observed") >= MIN_SUFFICIENT_HOURS)
            .then(
                (
                    (
                        (pl.col("_p95_kwh") / pl.col("_median_kwh").clip(lower_bound=0.05) - 1.5)
                        / 5.0
                    ).clip(0.0, 1.0)
                    * 0.65
                    + ((pl.col("_pos_anomaly_count") / pl.col("hours_observed")) * 25.0).clip(
                        0.0, 1.0
                    )
                    * 0.35
                ).clip(0.0, 1.0)
            )
            .otherwise(0.0)
            .alias("short_spike_intensity"),
        )
        .with_columns(
            pl.when(pl.col("power_factor_mean").is_not_null())
            .then(((1.0 - pl.col("power_factor_mean")) * 3.0).clip(0.0, 1.0))
            .otherwise(None)
            .cast(pl.Float64)
            .alias("reactive_intensity"),
        )
        .select(
            "household_id",
            "hours_observed",
            "days_observed",
            "coverage_status",
            "total_kwh",
            "monthly_kwh",
            "peak_share",
            "load_factor",
            "night_base_ratio",
            "night_p10_kwh",
            "volatility_cv",
            "anomaly_count",
            "anomaly_rate",
            "power_factor_mean",
            "voltage_deviation_pct",
            "voltage_outage_hours",
            "reactive_ex_kwh",
            "solar_export_kwh",
            "solar_export_share",
            "short_spike_intensity",
            "reactive_intensity",
            "personal_peak_hour",
            "personal_peak_kw",
            "personal_peak_share",
            "daytime_share",
            "peak_regime",
            "creg_meta_daily_kwh",
            "creg_recent_daily_kwh",
            "creg_ratio_pct",
            "creg_band",
            "creg_excess_kwh_month",
            "creg_surcharge_factor",
        )
        .sort("household_id")
    )

    return AmiFeaturesResult(
        household_features=household_features,
        hourly_profiles=hourly_profiles,
        anomaly_events=anomaly_events,
        has_power_quality=has_power_quality,
        temporal_coverage_days=temporal_coverage_days,
    )


def normalize_cycle_date_expr(col_name: str = "cycle_date") -> pl.Expr:
    """Parse cycle dates (`YYYY-MM-DD`, ISO datetime, or `YYYY-MM`) to naive Datetime(us)."""
    text = pl.col(col_name).cast(pl.String).str.strip_chars()
    ym_expanded = (
        pl.when(text.str.contains(r"^\d{4}-\d{2}$")).then(text + pl.lit("-01")).otherwise(text)
    )
    return pl.coalesce(
        [
            ym_expanded.str.to_datetime(strict=False),
            ym_expanded.str.to_date("%Y-%m-%d", strict=False).cast(pl.Datetime("us")),
        ]
    )


def compute_ami_features_until(
    ami_frame: pl.LazyFrame | pl.DataFrame,
    cutoffs_df: pl.DataFrame,
    peak_hours: list[int] | tuple[int, ...] = (18, 19, 20, 21),
) -> pl.DataFrame:
    """Aggregate AMI features per (household_id, cycle_date) with timestamp < cycle_date."""
    empty_schema = {
        "household_id": pl.String,
        "cycle_date": pl.Datetime("us"),
        "hours_observed": pl.Int64,
        "monthly_kwh": pl.Float64,
        "peak_share": pl.Float64,
        "load_factor": pl.Float64,
        "night_base_ratio": pl.Float64,
        "volatility_cv": pl.Float64,
        "anomaly_rate": pl.Float64,
    }
    if cutoffs_df.is_empty():
        return pl.DataFrame(schema=empty_schema)

    lf = ami_frame.lazy() if isinstance(ami_frame, pl.DataFrame) else ami_frame
    cutoff_dtype = cutoffs_df.schema.get("cycle_date")
    if isinstance(cutoff_dtype, pl.Datetime):
        cycle_expr = (
            pl.col("cycle_date").dt.replace_time_zone(None).cast(pl.Datetime("us"))
            if cutoff_dtype.time_zone is not None
            else pl.col("cycle_date").cast(pl.Datetime("us"))
        )
    elif cutoff_dtype == pl.Date:
        cycle_expr = pl.col("cycle_date").cast(pl.Datetime("us"))
    else:
        cycle_expr = normalize_cycle_date_expr("cycle_date")

    normalized_cutoffs = (
        cutoffs_df.select(
            pl.col("household_id").cast(pl.String).str.strip_chars().alias("household_id"),
            cycle_expr.alias("cycle_date"),
        )
        .filter(pl.col("household_id").is_not_null() & pl.col("cycle_date").is_not_null())
        .unique(subset=["household_id", "cycle_date"])
    )
    if normalized_cutoffs.is_empty():
        return pl.DataFrame(schema=empty_schema)

    peak_list = list(peak_hours)
    night_list = list(NIGHT_HOURS)

    cols = set(lf.collect_schema().names())
    extra_export = (
        pl.col("export_kwh").fill_null(0.0).clip(lower_bound=0.0)
        if "export_kwh" in cols
        else pl.lit(0.0)
    )
    pre_extracted_export = (
        pl.col("solar_export_kwh").fill_null(0.0).clip(lower_bound=0.0)
        if "solar_export_kwh" in cols
        else pl.lit(0.0)
    )
    neg_active_export = (-pl.col("active_kwh").fill_null(0.0)).clip(lower_bound=0.0)
    export_expr = pl.max_horizontal(pre_extracted_export, neg_active_export + extra_export)

    joined = (
        lf.filter(pl.col("active_kwh").is_not_null())
        .select(
            pl.col("household_id").cast(pl.String).str.strip_chars().alias("household_id"),
            pl.col("timestamp").cast(pl.Datetime("us")).alias("timestamp"),
            pl.col("active_kwh").clip(lower_bound=0.0).alias("active_kwh"),
            export_expr.alias("solar_export_kwh"),
        )
        .join(normalized_cutoffs.lazy(), on="household_id", how="inner")
        .filter(pl.col("timestamp") < pl.col("cycle_date"))
        .with_columns(
            pl.col("timestamp").dt.hour().cast(pl.Int32).alias("hour"),
            pl.col("timestamp").dt.date().alias("date"),
            pl.col("timestamp").dt.quarter().cast(pl.Int32).alias("quarter_bucket"),
            (pl.col("timestamp").dt.weekday() >= 6).alias("is_weekend"),
            (pl.col("active_kwh") + pl.col("solar_export_kwh")).alias("bidir_active_kwh"),
        )
    )

    scored = _apply_mad_anomaly_scoring(
        joined,
        ["household_id", "cycle_date"],
        has_solar_column=True,
    ).collect()

    if scored.is_empty():
        return normalized_cutoffs.with_columns(
            pl.lit(0, dtype=pl.Int64).alias("hours_observed"),
            pl.lit(0.0, dtype=pl.Float64).alias("monthly_kwh"),
            pl.lit(0.0, dtype=pl.Float64).alias("peak_share"),
            pl.lit(0.0, dtype=pl.Float64).alias("load_factor"),
            pl.lit(0.0, dtype=pl.Float64).alias("night_base_ratio"),
            pl.lit(0.0, dtype=pl.Float64).alias("volatility_cv"),
            pl.lit(0.0, dtype=pl.Float64).alias("anomaly_rate"),
        ).sort(["household_id", "cycle_date"])

    daily_stats = (
        scored.group_by(["household_id", "cycle_date", "date"])
        .agg(pl.col("active_kwh").sum().alias("_daily_kwh"))
        .group_by(["household_id", "cycle_date"])
        .agg(
            pl.col("_daily_kwh").mean().fill_null(0.0).alias("_daily_mean"),
            pl.col("_daily_kwh").std().fill_null(0.0).alias("_daily_std"),
        )
    )

    aggregated = (
        scored.group_by(["household_id", "cycle_date"])
        .agg(
            pl.len().cast(pl.Int64).alias("hours_observed"),
            pl.col("date").n_unique().alias("_days_observed"),
            pl.col("active_kwh").sum().alias("_total_kwh"),
            pl.col("active_kwh").mean().alias("_mean_kwh"),
            pl.col("active_kwh").max().alias("_max_kwh"),
            pl.col("active_kwh")
            .filter(pl.col("hour").is_in(peak_list))
            .sum()
            .fill_null(0.0)
            .alias("_peak_kwh"),
            pl.col("active_kwh")
            .filter(pl.col("hour").is_in(night_list))
            .quantile(0.10, interpolation="linear")
            .fill_null(0.0)
            .alias("_night_p10_kwh"),
            pl.col("solar_export_kwh").sum().alias("_solar_export_kwh"),
            pl.col("bidir_active_kwh").sum().alias("_bidir_total_kwh"),
            pl.col("bidir_active_kwh").mean().alias("_bidir_mean_kwh"),
            pl.col("bidir_active_kwh").max().alias("_bidir_max_kwh"),
            pl.col("bidir_active_kwh")
            .filter(pl.col("hour").is_in(peak_list))
            .sum()
            .fill_null(0.0)
            .alias("_bidir_peak_kwh"),
            pl.col("is_anomaly_reading").sum().cast(pl.Int64).alias("_anomaly_count"),
        )
        .join(daily_stats, on=["household_id", "cycle_date"], how="left")
        .with_columns(
            (
                pl.when((pl.col("_total_kwh") + pl.col("_solar_export_kwh")) > 0.0)
                .then(
                    pl.col("_solar_export_kwh")
                    / (pl.col("_total_kwh") + pl.col("_solar_export_kwh"))
                )
                .otherwise(0.0)
                > PROSUMER_EXPORT_THRESHOLD
            ).alias("_is_prosumer"),
        )
        .with_columns(
            pl.when(pl.col("_total_kwh") > 0.0)
            .then(pl.col("_mean_kwh") * HOURS_PER_MONTH)
            .otherwise(0.0)
            .alias("monthly_kwh"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_total_kwh") > 0.0))
            .then((pl.col("_bidir_peak_kwh") / pl.col("_bidir_total_kwh")).clip(0.0, 1.0))
            .when(pl.col("_total_kwh") > 0.0)
            .then((pl.col("_peak_kwh") / pl.col("_total_kwh")).clip(0.0, 1.0))
            .otherwise(0.0)
            .alias("peak_share"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_max_kwh") > 0.0))
            .then((pl.col("_bidir_mean_kwh") / pl.col("_bidir_max_kwh")).clip(0.0, 1.0))
            .when(pl.col("_max_kwh") > 0.0)
            .then((pl.col("_mean_kwh") / pl.col("_max_kwh")).clip(0.0, 1.0))
            .otherwise(0.0)
            .alias("load_factor"),
            pl.when(pl.col("_is_prosumer") & (pl.col("_bidir_mean_kwh") > 0.0))
            .then((pl.col("_night_p10_kwh") / pl.col("_bidir_mean_kwh")).clip(lower_bound=0.0))
            .when(pl.col("_mean_kwh") > 0.0)
            .then((pl.col("_night_p10_kwh") / pl.col("_mean_kwh")).clip(lower_bound=0.0))
            .otherwise(0.0)
            .alias("night_base_ratio"),
            pl.when((pl.col("_daily_mean") > 0.0) & (pl.col("_days_observed") >= 2))
            .then((pl.col("_daily_std") / pl.col("_daily_mean")).clip(lower_bound=0.0))
            .otherwise(0.0)
            .alias("volatility_cv"),
            pl.when(pl.col("hours_observed") > 0)
            .then(pl.col("_anomaly_count") / pl.col("hours_observed"))
            .otherwise(0.0)
            .alias("anomaly_rate"),
        )
        .select(
            "household_id",
            "cycle_date",
            "hours_observed",
            "monthly_kwh",
            "peak_share",
            "load_factor",
            "night_base_ratio",
            "volatility_cv",
            "anomaly_rate",
        )
    )

    return (
        normalized_cutoffs.join(aggregated, on=["household_id", "cycle_date"], how="left")
        .with_columns(
            pl.col("hours_observed").fill_null(0),
            pl.col("monthly_kwh").fill_null(0.0),
            pl.col("peak_share").fill_null(0.0),
            pl.col("load_factor").fill_null(0.0),
            pl.col("night_base_ratio").fill_null(0.0),
            pl.col("volatility_cv").fill_null(0.0),
            pl.col("anomaly_rate").fill_null(0.0),
        )
        .sort(["household_id", "cycle_date"])
    )
