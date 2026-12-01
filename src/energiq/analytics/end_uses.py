"""2-layer end-use decomposition: exact 24h Layer 1 blocks, 5 NILM signals, and coherence."""

import json
from typing import Any

import polars as pl

from energiq.config import EndUseProxiesConfig

NIGHT_HOURS = (0, 1, 2, 3, 4, 5)
DAY_HOURS = (6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17)
PEAK_HOURS = (18, 19, 20)
DEFAULT_TARIFF_COP = 890.0


def _build_layer2_json(
    is_sufficient: bool,
    total_24: float,
    bill_cop: float,
    c_base: float,
    c_day: float,
    c_peak: float,
    c_anom: float,
    spike_sig: float,
    has_reactive_sig: bool,
    reactive_sig: float,
    solar_share: float,
    proxies: EndUseProxiesConfig,
) -> str:
    if not is_sufficient or total_24 <= 1e-9:
        empty = [
            {
                "key": cat.key,
                "label": cat.label,
                "min_pct": 0,
                "max_pct": 0,
                "estimated_cop_min": 0,
                "estimated_cop_max": 0,
                "signal_status": "sin_cobertura",
                "is_orientative_proxy": True,
            }
            for cat in proxies.categories
        ]
        return json.dumps(empty, ensure_ascii=False)

    block_scores: dict[str, float] = {
        "carga_base": c_base,
        "bloque_diurno": c_day,
        "pico_nocturno": c_peak,
        "componente_reactiva_o_picos": c_anom,
        "picos_cortos": spike_sig * 100.0,
        "reactiva_motora": reactive_sig * 100.0 if has_reactive_sig else 20.0,
        "solar_exportacion": solar_share * 100.0,
    }

    layer2: list[dict[str, Any]] = []
    for cat in proxies.categories:
        if cat.driver_block == "solar_exportacion" and solar_share <= 0.005:
            low, high = 0, 0
            status = "sin_excedente_solar"
        elif cat.driver_block == "solar_exportacion":
            center = max(4, min(28, int(round(solar_share * 100.0))))
            low = max(1, center - 3)
            high = min(40, center + 5)
            status = "detectada"
        elif cat.driver_block == "reactiva_motora" and not has_reactive_sig:
            low, high = max(4, cat.min_pct - 2), max(10, cat.max_pct - 4)
            status = "sin_medicion_reactiva"
        else:
            driver_val = block_scores.get(cat.driver_block, 25.0)
            span = max(4, cat.max_pct - cat.min_pct)
            center_shift = max(-0.45, min(0.45, (driver_val - 28.0) / 55.0))
            low = int(round(max(2, cat.min_pct + center_shift * span * 0.55)))
            high = int(round(min(88, max(low + 4, cat.max_pct + center_shift * span * 0.55))))
            status = "detectada" if driver_val >= 30.0 else "moderada"

        cop_min = int(round(bill_cop * (min(low, high) / 100.0), -2)) if bill_cop > 0 else 0
        cop_max = int(round(bill_cop * (max(low, high) / 100.0), -2)) if bill_cop > 0 else 0
        layer2.append(
            {
                "key": cat.key,
                "label": cat.label,
                "min_pct": min(low, high),
                "max_pct": max(low, high),
                "estimated_cop_min": max(0, cop_min),
                "estimated_cop_max": max(0, cop_max),
                "signal_status": status,
                "is_orientative_proxy": True,
            }
        )
    return json.dumps(layer2, ensure_ascii=False)


def estimate_end_uses_two_layers(
    features_df: pl.DataFrame,
    hourly_profiles: pl.DataFrame,
    proxies: EndUseProxiesConfig,
    peak_hours: tuple[int, ...] = PEAK_HOURS,
    tariff_cop_per_kwh: float = DEFAULT_TARIFF_COP,
) -> pl.DataFrame:
    """Compute exact 24h Layer 1 blocks (100% sum), 5 Layer 2 signals, and coherence."""
    peak_set = set(peak_hours)
    night_set = set(NIGHT_HOURS)
    # Include all remaining active/evening hours (including 21..23) so zero hours are dropped
    evening_hours = sorted(peak_set | ({21, 22, 23} - night_set))
    day_hours = sorted(set(range(24)) - night_set - set(evening_hours))

    n_day = max(1, len(day_hours))
    n_evening = max(1, len(evening_hours))

    optional_cols = [
        c
        for c in (
            "monthly_kwh",
            "current_bill_cop",
            "solar_export_share",
            "short_spike_intensity",
            "reactive_intensity",
        )
        if c in features_df.columns
    ]

    # Classify every hour 0..23 into one of 3 exhaustive blocks (night, day, evening_peak)
    block_profiles = hourly_profiles.with_columns(
        pl.when(pl.col("hour").is_in(list(night_set)))
        .then(pl.lit("night"))
        .when(pl.col("hour").is_in(day_hours))
        .then(pl.lit("day"))
        .otherwise(pl.lit("evening"))
        .alias("_block")
    )

    block_sums = block_profiles.group_by("household_id").agg(
        pl.col("household_kwh").sum().alias("_total_24h"),
        pl.col("household_kwh")
        .filter(pl.col("_block") == "night")
        .mean()
        .fill_null(0.0)
        .alias("_night_avg"),
        pl.col("household_kwh")
        .filter(pl.col("_block") == "day")
        .sum()
        .fill_null(0.0)
        .alias("_day_sum"),
        pl.col("household_kwh")
        .filter(pl.col("_block") == "evening")
        .sum()
        .fill_null(0.0)
        .alias("_evening_sum"),
    )

    # Vectorized schedule-agnostic coherence: 1 - L1 reconstruction error vs block averages
    recon_profiles = (
        block_profiles.join(block_sums, on="household_id", how="left")
        .with_columns(
            pl.min_horizontal(pl.col("_total_24h") * 0.65 / 24.0, pl.col("_night_avg")).alias(
                "_base_h"
            )
        )
        .with_columns(
            pl.when(pl.col("_block") == "night")
            .then(pl.col("_night_avg"))
            .when(pl.col("_block") == "day")
            .then(pl.max_horizontal(pl.col("_base_h"), pl.col("_day_sum") / n_day))
            .otherwise(pl.max_horizontal(pl.col("_base_h"), pl.col("_evening_sum") / n_evening))
            .alias("_recon_h")
        )
        .group_by("household_id")
        .agg(
            (pl.col("household_kwh") - pl.col("_recon_h")).abs().sum().alias("_l1_err"),
            pl.col("_total_24h").first().alias("_tot"),
        )
        .with_columns(
            pl.when(pl.col("_tot") > 1e-9)
            .then((1.0 - (pl.col("_l1_err") / pl.col("_tot"))).clip(0.0, 1.0))
            .otherwise(0.0)
            .round(3)
            .alias("coherence_score")
        )
        .select("household_id", "coherence_score")
    )

    base = (
        features_df.select(
            ["household_id", "coverage_status", "anomaly_rate", "volatility_cv", *optional_cols]
        )
        .join(block_sums, on="household_id", how="left")
        .join(recon_profiles, on="household_id", how="left")
    )

    for col in ("monthly_kwh", "current_bill_cop", "solar_export_share"):
        if col not in base.columns:
            base = base.with_columns(pl.lit(None, dtype=pl.Float64).alias(col))
    for col in ("short_spike_intensity", "reactive_intensity"):
        if col not in base.columns:
            base = base.with_columns(pl.lit(None, dtype=pl.Float64).alias(col))

    # Vectorized exact Layer 1 block decomposition (100% of 24h energy, zero artificial 4% floor)
    computed = (
        base.with_columns(
            pl.col("_total_24h").fill_null(0.0).alias("_tot"),
            pl.min_horizontal(
                pl.col("_total_24h").fill_null(0.0) * 0.65,
                pl.col("_night_avg").fill_null(0.0) * 24.0,
            ).alias("_base_24h"),
            pl.when(pl.col("reactive_intensity").is_not_null())
            .then(
                (
                    pl.col("reactive_intensity").clip(0.0, 1.0) * 0.12
                    + (pl.col("anomaly_rate").fill_null(0.0) * 2.5).clip(0.0, 0.10)
                ).clip(0.0, 0.22)
            )
            .otherwise(
                (
                    pl.col("anomaly_rate").fill_null(0.0) * 3.0
                    + (pl.col("short_spike_intensity").fill_null(0.0) - 0.15).clip(0.0, 1.0) * 0.12
                ).clip(0.0, 0.20)
            )
            .alias("_anom_w"),
        )
        .with_columns(
            (pl.col("_day_sum").fill_null(0.0) - (pl.col("_base_24h") * n_day / 24.0))
            .clip(lower_bound=0.0)
            .alias("_day_exc"),
            (pl.col("_evening_sum").fill_null(0.0) - (pl.col("_base_24h") * n_evening / 24.0))
            .clip(lower_bound=0.0)
            .alias("_peak_exc"),
        )
        .with_columns(
            (pl.col("_base_24h") + pl.col("_day_exc") + pl.col("_peak_exc")).alias("_raw_sum")
        )
        .with_columns(
            pl.when((pl.col("coverage_status") != "sufficient") | (pl.col("_tot") <= 1e-9))
            .then(0.0)
            .when(pl.col("_raw_sum") <= 1e-9)
            .then(34.0)
            .otherwise(
                ((pl.col("_base_24h") / pl.col("_raw_sum")) * (1.0 - pl.col("_anom_w")) * 100.0)
            )
            .round(2)
            .alias("carga_base_pct"),
            pl.when((pl.col("coverage_status") != "sufficient") | (pl.col("_tot") <= 1e-9))
            .then(0.0)
            .when(pl.col("_raw_sum") <= 1e-9)
            .then(33.0)
            .otherwise(
                ((pl.col("_day_exc") / pl.col("_raw_sum")) * (1.0 - pl.col("_anom_w")) * 100.0)
            )
            .round(2)
            .alias("bloque_diurno_pct"),
            pl.when((pl.col("coverage_status") != "sufficient") | (pl.col("_tot") <= 1e-9))
            .then(0.0)
            .when(pl.col("_raw_sum") <= 1e-9)
            .then(33.0)
            .otherwise(
                ((pl.col("_peak_exc") / pl.col("_raw_sum")) * (1.0 - pl.col("_anom_w")) * 100.0)
            )
            .round(2)
            .alias("pico_nocturno_pct"),
        )
        .with_columns(
            pl.when(
                (pl.col("coverage_status") == "sufficient")
                & (pl.col("_tot") > 1e-9)
                & (pl.col("_raw_sum") > 1e-9)
                & (pl.col("_anom_w") <= 1e-9)
            )
            .then(
                (100.0 - (pl.col("carga_base_pct") + pl.col("bloque_diurno_pct"))).clip(0.0, 100.0)
            )
            .otherwise(pl.col("pico_nocturno_pct"))
            .round(2)
            .alias("pico_nocturno_pct"),
            pl.when(
                (pl.col("coverage_status") != "sufficient")
                | (pl.col("_tot") <= 1e-9)
                | (pl.col("_raw_sum") <= 1e-9)
                | (pl.col("_anom_w") <= 1e-9)
            )
            .then(0.0)
            .otherwise(
                (
                    100.0
                    - (
                        pl.col("carga_base_pct")
                        + pl.col("bloque_diurno_pct")
                        + pl.col("pico_nocturno_pct")
                    )
                ).clip(0.0, 100.0)
            )
            .round(2)
            .alias("componente_reactiva_o_picos_pct"),
            pl.when((pl.col("coverage_status") != "sufficient") | (pl.col("_tot") <= 1e-9))
            .then(0.0)
            .otherwise(pl.col("coherence_score").fill_null(0.0))
            .alias("coherence_score"),
        )
    )

    # Serialize Layer 2 JSON per household using vectorized columns already computed
    layer2_col: list[str] = []
    for row in computed.select(
        "coverage_status",
        "_tot",
        "monthly_kwh",
        "current_bill_cop",
        "carga_base_pct",
        "bloque_diurno_pct",
        "pico_nocturno_pct",
        "componente_reactiva_o_picos_pct",
        "short_spike_intensity",
        "reactive_intensity",
        "anomaly_rate",
        "volatility_cv",
        "solar_export_share",
    ).iter_rows(named=True):
        is_suff = str(row["coverage_status"]) == "sufficient"
        m_kwh = float(row["monthly_kwh"] or 0.0)
        bill_cop = float(row["current_bill_cop"] or (m_kwh * tariff_cop_per_kwh))
        spike_raw = row["short_spike_intensity"]
        spike_sig = (
            float(spike_raw)
            if spike_raw is not None
            else min(
                1.0,
                float(row["anomaly_rate"] or 0.0) * 18.0
                + float(row["volatility_cv"] or 0.0) * 0.35,
            )
        )
        react_raw = row["reactive_intensity"]
        has_react = react_raw is not None
        react_sig = float(react_raw) if has_react else 0.0
        layer2_col.append(
            _build_layer2_json(
                is_sufficient=is_suff,
                total_24=float(row["_tot"] or 0.0),
                bill_cop=bill_cop,
                c_base=float(row["carga_base_pct"] or 0.0),
                c_day=float(row["bloque_diurno_pct"] or 0.0),
                c_peak=float(row["pico_nocturno_pct"] or 0.0),
                c_anom=float(row["componente_reactiva_o_picos_pct"] or 0.0),
                spike_sig=spike_sig,
                has_reactive_sig=has_react,
                reactive_sig=react_sig,
                solar_share=float(row["solar_export_share"] or 0.0),
                proxies=proxies,
            )
        )

    return (
        computed.select(
            "household_id",
            "carga_base_pct",
            "bloque_diurno_pct",
            "pico_nocturno_pct",
            "componente_reactiva_o_picos_pct",
            "coherence_score",
        )
        .with_columns(pl.Series("end_use_layer2_json", layer2_col, dtype=pl.String))
        .sort("household_id")
    )
