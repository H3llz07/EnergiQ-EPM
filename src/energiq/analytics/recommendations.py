"""Signal-linked portfolio recommendations (max 3 prioritized per household in kWh/COP)."""

import polars as pl

from energiq.config import OffersCatalogConfig

MAX_OFFERS_PER_HOUSEHOLD = 3
MIN_EFFECTIVE_TARIFF_COP = 250.0
MAX_EFFECTIVE_TARIFF_COP = 1500.0
OVERLAP_DAMPENING_FACTOR = 0.78


def _offer_match_expr(rule: str) -> tuple[pl.Expr, str, str, pl.Expr]:
    """Return vectorized (matches_expr, signal_key, signal_label, reason_expr) for an offer rule."""
    curva = pl.col("curva_punta").fill_null(50.0)
    carga = pl.col("carga_base").fill_null(50.0)
    calidad = pl.col("calidad_electrica")
    seg = pl.col("segment").fill_null("")
    risk_lvl = pl.col("tariff_risk_level").fill_null("bajo")
    prob = pl.col("delinquency_probability").fill_null(0.0)
    spike = pl.col("short_spike_intensity").fill_null(0.0)
    reactive = pl.col("reactive_intensity").fill_null(0.0)

    if rule == "pico_nocturno_high":
        cond = (curva < 68.0) | (seg == "pico_nocturno") | (spike >= 0.45)
        reason = pl.format(
            "Curva en punta ({}/100) muestra margen alto de desplazamiento nocturno.",
            curva.round(1),
        )
        return cond, "pico_nocturno_y_punta", "Señal: Pico nocturno (18:00–21:00)", reason

    if rule == "carga_base_high":
        cond = (carga < 68.0) | (seg == "carga_base_elevada")
        reason = pl.format(
            "Carga base ({}/100) revela consumo continuo elevado en madrugada.",
            carga.round(1),
        )
        return cond, "refrigeracion_carga_base", "Señal: Refrigeración y carga base 24h", reason

    if rule == "calidad_electrica_low":
        cond = (calidad.is_not_null() & (calidad < 68.0)) | (reactive >= 0.35)
        reason = (
            pl.when(calidad.is_not_null())
            .then(
                pl.format(
                    "Calidad eléctrica ({}/100) sugiere cargas motoras/reactivas relevantes.",
                    calidad.round(1),
                )
            )
            .otherwise(
                pl.format(
                    "Calidad eléctrica ({}%) sugiere cargas motoras/reactivas relevantes.",
                    (reactive * 100.0).round(0),
                )
            )
        )
        return cond, "lavadora_motores_reactiva", "Señal: Cargas motoras y reactiva", reason

    if rule == "tariff_risk_elevated":
        cond = risk_lvl.is_in(["medio", "alto"]) | (prob >= 0.35)
        reason = pl.format(
            "Salud de pago en riesgo '{}' amerita acompañamiento preventivo sin costo.",
            risk_lvl,
        )
        return cond, "exposicion_tarifaria", "Señal: Riesgo de alza tarifaria", reason

    return pl.lit(False), "", "", pl.lit("")


def _empty_recommendations_df() -> pl.DataFrame:
    return pl.DataFrame(
        schema={
            "household_id": pl.String,
            "offer_id": pl.String,
            "title": pl.String,
            "category": pl.String,
            "description": pl.String,
            "saving_kwh_month": pl.Float64,
            "saving_cop_month": pl.Float64,
            "peak_reduction_kw": pl.Float64,
            "estimated_cost_cop": pl.Int64,
            "rule_reason": pl.String,
            "trigger_signal": pl.String,
            "trigger_signal_label": pl.String,
            "projected_ice_delta": pl.Float64,
        }
    )


def generate_recommendations(
    households_df: pl.DataFrame,
    catalog: OffersCatalogConfig,
) -> pl.DataFrame:
    """Generate max 3 subsidy-aware, signal-linked prioritized recommendations per household."""
    suff = households_df.filter(
        (pl.col("coverage_status") == "sufficient") & (pl.col("monthly_kwh").fill_null(0.0) > 0.0)
    )
    if suff.is_empty() or not catalog.offers:
        return _empty_recommendations_df()

    default_tariff = float(catalog.tariff_cop_per_kwh)
    for opt_col, default_val in (
        ("curva_punta", 50.0),
        ("carga_base", 50.0),
        ("calidad_electrica", None),
        ("segment", ""),
        ("tariff_risk_level", "bajo"),
        ("delinquency_probability", 0.0),
        ("short_spike_intensity", 0.0),
        ("reactive_intensity", 0.0),
        ("current_bill_cop", None),
        ("peak_kw", None),
    ):
        if opt_col not in suff.columns:
            dtype = pl.String if isinstance(default_val, str) else pl.Float64
            suff = suff.with_columns(pl.lit(default_val, dtype=dtype).alias(opt_col))

    hh_prep = suff.select(
        "household_id",
        "monthly_kwh",
        "curva_punta",
        "carga_base",
        "calidad_electrica",
        "segment",
        "tariff_risk_level",
        "delinquency_probability",
        "short_spike_intensity",
        "reactive_intensity",
        pl.when(pl.col("peak_kw").is_not_null() & (pl.col("peak_kw") > 0.0))
        .then(pl.col("peak_kw"))
        .otherwise((pl.col("monthly_kwh") / 720.0) * 1.45)
        .alias("_eff_peak_kw"),
        # Subsidy-aware effective household tariff (avoids overstating COP savings in Strata 1-2)
        pl.when(pl.col("current_bill_cop").is_not_null() & (pl.col("current_bill_cop") > 0.0))
        .then(
            (pl.col("current_bill_cop") / pl.col("monthly_kwh")).clip(
                MIN_EFFECTIVE_TARIFF_COP, MAX_EFFECTIVE_TARIFF_COP
            )
        )
        .otherwise(default_tariff)
        .alias("_eff_tariff"),
        (
            (pl.col("tariff_risk_level").fill_null("bajo") == "alto")
            | (pl.col("delinquency_probability").fill_null(0.0) >= 0.45)
        ).alias("_is_vulnerable"),
    )

    offers_df = pl.DataFrame(
        [
            {
                "offer_id": offer.id,
                "title": offer.title,
                "category": offer.category,
                "description": offer.description,
                "eligibility_rule": offer.eligibility_rule,
                "_mid_saving_pct": 0.5 * (offer.saving_kwh_pct_min + offer.saving_kwh_pct_max),
                "_peak_shift_pct": float(offer.peak_shift_pct),
                "estimated_cost_cop": int(offer.estimated_cost_cop),
                "_catalog_order": idx,
            }
            for idx, offer in enumerate(catalog.offers)
        ]
    )

    crossed = hh_prep.join(offers_df, how="cross")

    # Build vectorized rule expressions across catalog eligibility rules
    match_expr = pl.lit(False)
    sig_key_expr = pl.lit("uso_general_punta")
    sig_lbl_expr = pl.lit("Señal: Consumo en ventana punta")
    reason_expr = pl.lit("Acción preventiva de respaldo para suavizar el consumo en ventana punta.")

    for rule_name in (
        "tariff_risk_elevated",
        "calidad_electrica_low",
        "carga_base_high",
        "pico_nocturno_high",
    ):
        cond, sk, sl, r_expr = _offer_match_expr(rule_name)
        is_rule = pl.col("eligibility_rule") == rule_name
        match_expr = pl.when(is_rule).then(cond).otherwise(match_expr)
        sig_key_expr = pl.when(is_rule & cond).then(pl.lit(sk)).otherwise(sig_key_expr)
        sig_lbl_expr = pl.when(is_rule & cond).then(pl.lit(sl)).otherwise(sig_lbl_expr)
        reason_expr = pl.when(is_rule & cond).then(r_expr).otherwise(reason_expr)

    evaluated = (
        crossed.with_columns(
            match_expr.alias("_matched"),
            sig_key_expr.alias("trigger_signal"),
            sig_lbl_expr.alias("trigger_signal_label"),
            reason_expr.alias("rule_reason"),
        )
        .with_columns(
            pl.when(pl.col("_matched")).then(1.0).otherwise(0.85).alias("_scale_m"),
            pl.when(pl.col("_is_vulnerable")).then(1.8).otherwise(0.4).alias("_cost_w"),
        )
        .with_columns(
            (pl.col("monthly_kwh") * pl.col("_mid_saving_pct") * pl.col("_scale_m")).alias(
                "_raw_saving_kwh"
            ),
            (pl.col("_eff_peak_kw") * pl.col("_peak_shift_pct") * pl.col("_scale_m")).alias(
                "_raw_peak_red"
            ),
            pl.when(pl.col("_matched"))
            .then(
                (pl.col("_mid_saving_pct") * 42.0 + pl.col("_peak_shift_pct") * 22.0).clip(
                    0.0, 10.0
                )
            )
            .otherwise(
                (pl.col("_mid_saving_pct") * 36.0 + pl.col("_peak_shift_pct") * 18.0).clip(0.0, 8.5)
            )
            .alias("_raw_ice_delta"),
        )
        .with_columns(
            (pl.col("_raw_saving_kwh") * pl.col("_eff_tariff")).alias("_raw_saving_cop"),
        )
        .with_columns(
            (
                (pl.col("_raw_saving_cop") / 1000.0)
                + pl.col("_raw_peak_red") * 18.0
                - (pl.col("estimated_cost_cop") / 15_000.0) * pl.col("_cost_w")
                - pl.when(pl.col("_matched")).then(0.0).otherwise(2.5)
                # For vulnerable households in fallback, strongly favor zero-cost offers first
                - pl.when(
                    ~pl.col("_matched")
                    & pl.col("_is_vulnerable")
                    & (pl.col("estimated_cost_cop") > 0)
                )
                .then(10.0)
                .otherwise(0.0)
            ).alias("_priority_score")
        )
    )

    matched_counts = (
        evaluated.filter(pl.col("_matched"))
        .group_by("household_id")
        .agg(pl.len().alias("_n_matched"))
    )

    # Keep all matched offers + up to enough fallback offers to reach >=2 options per household
    ranked = (
        evaluated.join(matched_counts, on="household_id", how="left")
        .with_columns(pl.col("_n_matched").fill_null(0))
        .sort(
            ["household_id", "_matched", "_priority_score", "_catalog_order"],
            descending=[False, True, True, False],
        )
        .with_columns(pl.int_range(pl.len()).over("household_id").alias("_hh_rank"))
        .filter(pl.col("_matched") | ((pl.col("_n_matched") < 2) & (pl.col("_hh_rank") < 2)))
        .filter(pl.col("_hh_rank") < MAX_OFFERS_PER_HOUSEHOLD)
        # Apply overlap dampening when multiple offers target the same trigger_signal or category
        .with_columns(
            pl.int_range(pl.len()).over(["household_id", "trigger_signal"]).alias("_sig_dup_idx"),
            pl.int_range(pl.len()).over(["household_id", "category"]).alias("_cat_dup_idx"),
        )
        .with_columns(
            pl.when((pl.col("_sig_dup_idx") > 0) | (pl.col("_cat_dup_idx") > 0))
            .then(OVERLAP_DAMPENING_FACTOR)
            .otherwise(1.0)
            .alias("_overlap_factor")
        )
        .select(
            "household_id",
            "offer_id",
            "title",
            "category",
            "description",
            (pl.col("_raw_saving_kwh") * pl.col("_overlap_factor"))
            .round(2)
            .alias("saving_kwh_month"),
            (pl.col("_raw_saving_cop") * pl.col("_overlap_factor"))
            .round(2)
            .alias("saving_cop_month"),
            (pl.col("_raw_peak_red") * pl.col("_overlap_factor"))
            .round(4)
            .alias("peak_reduction_kw"),
            pl.col("estimated_cost_cop").cast(pl.Int64),
            "rule_reason",
            "trigger_signal",
            "trigger_signal_label",
            (pl.col("_raw_ice_delta") * pl.col("_overlap_factor"))
            .round(1)
            .alias("projected_ice_delta"),
        )
        .sort(["household_id", "saving_cop_month"], descending=[False, True])
    )

    if ranked.is_empty():
        return _empty_recommendations_df()
    return ranked
