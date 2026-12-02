"""Signal-linked EPM portfolio recommendations (max 3 prioritized per household in kWh/COP)."""

import polars as pl

from energiq.config import OffersCatalogConfig

MAX_OFFERS_PER_HOUSEHOLD = 3
MIN_EFFECTIVE_TARIFF_COP = 250.0
MAX_EFFECTIVE_TARIFF_COP = 1500.0
OVERLAP_DAMPENING_FACTOR = 0.78

ALL_RULE_NAMES = (
    "prepago_control_mora",
    "solar_baterias_almacenamiento",
    "reactiva_penalizada",
    "epm_a_tu_puerta_tecnico",
    "solar_techo_viable",
    "solar_comunitaria_vpp",
    "eficiencia_profunda",
    "escudo_tarifario_preventivo",
    # Backward-compatible legacy rule names
    "tariff_risk_elevated",
    "calidad_electrica_low",
    "carga_base_high",
    "pico_nocturno_high",
)


def _offer_match_expr(rule: str) -> tuple[pl.Expr, pl.Expr, str, str, pl.Expr]:
    """Return vectorized (matches, fit_bonus, signal_key, signal_label, reason_expr) for a rule."""
    ice = pl.col("ice_score").fill_null(55.0)
    curva = pl.col("curva_punta").fill_null(55.0)
    carga = pl.col("carga_base").fill_null(55.0)
    calidad = pl.col("calidad_electrica")
    seg = pl.col("segment").fill_null("")
    monthly = pl.col("monthly_kwh").fill_null(0.0)
    day_pct = pl.col("bloque_diurno_pct").fill_null(35.0)
    peak_pct = pl.col("pico_nocturno_pct").fill_null(20.0)
    risk_lvl = pl.col("tariff_risk_level").fill_null("bajo")
    prob = pl.col("delinquency_probability").fill_null(0.0)
    days_od = pl.col("days_overdue").fill_null(0)
    mora_months = pl.col("mora_interest_months").fill_null(0)
    spike = pl.col("short_spike_intensity").fill_null(0.0)
    reactive = pl.col("reactive_intensity").fill_null(0.0)
    reac_cop = pl.col("reactive_surcharge_total_cop").fill_null(0.0)
    reac_ex_kwh = pl.col("reactive_ex_kwh").fill_null(0.0)
    solar_share = pl.col("solar_export_share").fill_null(0.0)
    solar_kwh = pl.col("solar_export_kwh").fill_null(0.0)
    outage_h = pl.col("voltage_outage_hours").fill_null(0)

    # --- Official EPM Portfolio Rules ---
    if rule == "prepago_control_mora":
        cond = (risk_lvl == "alto") | (days_od >= 15) | (prob >= 0.55) | (mora_months >= 4)
        fit = (
            pl.when(days_od >= 90).then(14.0).when(days_od >= 15).then(10.0).otherwise(0.0)
            + pl.when(risk_lvl == "alto").then(8.0).otherwise(0.0)
            + (prob * 10.0)
            + pl.when(mora_months >= 6).then(4.0).otherwise(0.0)
        )
        reason = (
            pl.when(days_od > 0)
            .then(
                pl.format(
                    "Mora registrada de {} días (riesgo '{}', prob. {}%): "
                    "prepago evita acumulación de intereses.",
                    days_od,
                    risk_lvl,
                    (prob * 100.0).round(0).cast(pl.Int64),
                )
            )
            .otherwise(
                pl.format(
                    "Riesgo de pago '{}' (prob. {}%) con {} ciclos con intereses de mora.",
                    risk_lvl,
                    (prob * 100.0).round(0).cast(pl.Int64),
                    mora_months,
                )
            )
        )
        return cond, fit, "riesgo_mora_pago", "Señal: Salud de pago y mora", reason

    if rule == "solar_baterias_almacenamiento":
        is_prosumer = solar_share > 0.005
        high_peak_user = (
            (monthly >= 165.0)
            & ((peak_pct >= 16.0) | (curva < 68.0))
            & (days_od < 15)
            & (risk_lvl != "alto")
        )
        cond = is_prosumer | high_peak_user
        fit = (
            pl.when(is_prosumer)
            .then(30.0)
            .otherwise(
                9.5
                + ((monthly - 165.0) / 30.0).clip(0.0, 6.0)
                + ((100.0 - curva) / 15.0).clip(0.0, 5.0)
            )
        )
        reason = (
            pl.when(is_prosumer)
            .then(
                pl.format(
                    "Hogar prosumidor con {} kWh inyectados ({}% del flujo): "
                    "almacenamiento aprovecha excedentes solares en horario nocturno.",
                    solar_kwh.round(1),
                    (solar_share * 100.0).round(1),
                )
            )
            .otherwise(
                pl.format(
                    "Consumo alto ({} kWh/mes) con pico nocturno ({}% del día, "
                    "curva {}/100) justifica autogeneración con respaldo.",
                    monthly.round(0).cast(pl.Int64),
                    peak_pct.round(1),
                    curva.round(1),
                )
            )
        )
        return (
            cond,
            fit,
            "autogeneracion_almacenamiento",
            "Señal: Excedente solar / pico nocturno",
            reason,
        )

    if rule == "solar_techo_viable":
        cond = (
            (solar_share <= 0.005)
            & (monthly >= 130.0)
            & (day_pct >= 26.0)
            & (days_od < 30)
            & (risk_lvl != "alto")
        )
        fit = (
            10.5
            + ((monthly - 130.0) / 30.0).clip(0.0, 7.0)
            + ((day_pct - 26.0) / 8.0).clip(0.0, 5.0)
        )
        reason = pl.format(
            "Consumo de {} kWh/mes (>130 kWh subsistencia) con {}% de demanda "
            "en bloque diurno sin generación solar previa.",
            monthly.round(0).cast(pl.Int64),
            day_pct.round(1),
        )
        return cond, fit, "demanda_diurna_solar", "Señal: Consumo diurno sobre subsistencia", reason

    if rule == "solar_comunitaria_vpp":
        cond = (solar_share <= 0.005) & (
            (curva < 68.0)
            | (seg == "pico_nocturno")
            | (monthly < 150.0)
            | risk_lvl.is_in(["medio", "alto"])
        )
        fit = (
            6.5
            + ((70.0 - curva) / 12.0).clip(0.0, 6.0)
            + pl.when(monthly < 145.0).then(4.5).otherwise(0.0)
            + pl.when(seg == "pico_nocturno").then(3.5).otherwise(0.0)
        )
        reason = pl.format(
            "Curva punta ({}/100) y consumo de {} kWh/mes permiten capturar "
            "ahorro solar y flexibilidad sin inversión inicial.",
            curva.round(1),
            monthly.round(0).cast(pl.Int64),
        )
        return cond, fit, "pico_nocturno_y_punta", "Señal: Flexibilidad VPP / pico punta", reason

    if rule == "eficiencia_profunda":
        cond = (ice < 64.0) | (carga < 66.0) | (curva < 66.0) | (monthly >= 160.0)
        fit = (
            7.5
            + ((75.0 - ice) / 10.0).clip(0.0, 7.5)
            + pl.when(monthly >= 170.0).then(3.0).otherwise(0.0)
        )
        reason = pl.format(
            "ICE de {}/100 (carga base {}/100, curva punta {}/100) muestra "
            "alto margen de ahorro con diagnóstico técnico.",
            ice.round(1),
            carga.round(1),
            curva.round(1),
        )
        return cond, fit, "eficiencia_integral", "Señal: Brecha de eficiencia (ICE)", reason

    if rule == "epm_a_tu_puerta_tecnico":
        cond = (
            (carga < 68.0)
            | (calidad.is_not_null() & (calidad < 68.0))
            | (outage_h >= 50)
            | (reactive >= 0.30)
            | (seg == "carga_base_elevada")
        )
        calidad_fit = (
            pl.when(calidad.is_not_null())
            .then(((70.0 - calidad) / 12.0).clip(0.0, 5.5))
            .otherwise(0.0)
        )
        fit = (
            6.0
            + ((70.0 - carga) / 12.0).clip(0.0, 5.5)
            + calidad_fit
            + pl.when(outage_h >= 150).then(6.0).when(outage_h >= 50).then(3.0).otherwise(0.0)
        )
        reason = (
            pl.when(outage_h >= 100)
            .then(
                pl.format(
                    "Se detectan {} h sin tensión y carga base ({}/100): "
                    "revisión de red interna y electrodomésticos recomendada.",
                    outage_h,
                    carga.round(1),
                )
            )
            .otherwise(
                pl.format(
                    "Carga base ({}/100) y firma de electrodomésticos "
                    "(calidad {}/100) justifican mantenimiento preventivo.",
                    carga.round(1),
                    calidad.fill_null(50.0).round(1),
                )
            )
        )
        return cond, fit, "refrigeracion_carga_base", "Señal: Carga base y red interna", reason

    # --- Curated New EPM Business Proposals (Data-Justified) ---
    if rule == "reactiva_penalizada":
        cond = (
            (reac_cop >= 120_000.0)
            | (reac_ex_kwh >= 250.0)
            | (reactive >= 0.42)
            | (calidad.is_not_null() & (calidad < 55.0))
        )
        calidad_reac_fit = (
            pl.when(calidad.is_not_null())
            .then(((60.0 - calidad) / 12.0).clip(0.0, 4.0))
            .otherwise(0.0)
        )
        fit = (
            5.0
            + (reac_cop / 45_000.0).clip(0.0, 12.0)
            + (reac_ex_kwh / 150.0).clip(0.0, 5.0)
            + calidad_reac_fit
        )
        reason = (
            pl.when(reac_cop > 0.0)
            .then(
                pl.format(
                    "Recargos acumulados de ${} COP por energía reactiva en exceso "
                    "({} kVArh): compensación elimina penalización.",
                    reac_cop.round(0).cast(pl.Int64),
                    reac_ex_kwh.round(0).cast(pl.Int64),
                )
            )
            .otherwise(
                pl.format(
                    "Calidad eléctrica ({}/100, intensidad reactiva {}%) "
                    "evidencia cargas inductivas penalizables.",
                    calidad.fill_null(50.0).round(1),
                    (reactive * 100.0).round(0).cast(pl.Int64),
                )
            )
        )
        return cond, fit, "lavadora_motores_reactiva", "Señal: Recargo por energía reactiva", reason

    if rule == "escudo_tarifario_preventivo":
        # Strictly preventive: target early/medium risk homes without severe open arrears
        cond = (days_od < 30) & (
            (risk_lvl == "medio")
            | ((prob >= 0.28) & (prob < 0.65))
            | ((mora_months >= 2) & (risk_lvl != "alto"))
        )
        fit = (
            4.5
            + (prob * 7.0)
            + pl.when(risk_lvl == "medio").then(3.5).otherwise(1.5)
            + pl.when(mora_months >= 3).then(2.5).otherwise(0.0)
        )
        reason = pl.format(
            "Riesgo tarifario '{}' (prob. mora {}%): alertas semanales "
            "previenen atrasos recurrentes sin cambiar modalidad.",
            risk_lvl,
            (prob * 100.0).round(0).cast(pl.Int64),
        )
        return cond, fit, "exposicion_tarifaria", "Señal: Alerta preventiva tarifaria", reason

    # --- Backward-Compatible Legacy Rules ---
    if rule == "pico_nocturno_high":
        cond = (curva < 68.0) | (seg == "pico_nocturno") | (spike >= 0.45)
        fit = ((70.0 - curva) / 10.0).clip(0.0, 7.0)
        reason = pl.format(
            "Curva en punta ({}/100) muestra margen alto de desplazamiento nocturno.",
            curva.round(1),
        )
        return cond, fit, "pico_nocturno_y_punta", "Señal: Pico nocturno (18:00–21:00)", reason

    if rule == "carga_base_high":
        cond = (carga < 68.0) | (seg == "carga_base_elevada")
        fit = ((70.0 - carga) / 10.0).clip(0.0, 7.0)
        reason = pl.format(
            "Carga base ({}/100) revela consumo continuo elevado en madrugada.",
            carga.round(1),
        )
        return (
            cond,
            fit,
            "refrigeracion_carga_base",
            "Señal: Refrigeración y carga base 24h",
            reason,
        )

    if rule == "calidad_electrica_low":
        cond = (calidad.is_not_null() & (calidad < 68.0)) | (reactive >= 0.35)
        fit = (reactive * 8.0).clip(0.0, 8.0)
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
        return cond, fit, "lavadora_motores_reactiva", "Señal: Cargas motoras y reactiva", reason

    if rule == "tariff_risk_elevated":
        cond = risk_lvl.is_in(["medio", "alto"]) | (prob >= 0.35)
        fit = (prob * 10.0).clip(0.0, 10.0)
        reason = pl.format(
            "Salud de pago en riesgo '{}' amerita acompañamiento preventivo sin costo.",
            risk_lvl,
        )
        return cond, fit, "exposicion_tarifaria", "Señal: Riesgo de alza tarifaria", reason

    return pl.lit(False), pl.lit(0.0), "", "", pl.lit("")


def _empty_recommendations_df() -> pl.DataFrame:
    return pl.DataFrame(
        schema={
            "household_id": pl.String,
            "priority_rank": pl.Int64,
            "offer_id": pl.String,
            "title": pl.String,
            "category": pl.String,
            "is_official_epm": pl.Boolean,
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


def build_portfolio_csv_text(recs_df: pl.DataFrame) -> str:
    """Serialize prioritized EPM portfolio recommendations into deliverable portafolio.csv text."""
    if recs_df.is_empty():
        empty = pl.DataFrame(
            schema={
                "household_id": pl.String,
                "prioridad": pl.Int64,
                "codigo_producto": pl.String,
                "producto": pl.String,
                "origen_portafolio": pl.String,
                "categoria": pl.String,
                "justificacion_senales": pl.String,
                "senal_principal": pl.String,
                "ahorro_kwh_mes": pl.Float64,
                "ahorro_cop_mes": pl.Float64,
                "reduccion_pico_kw": pl.Float64,
                "delta_ice_proyectado": pl.Float64,
            }
        )
        return empty.write_csv()

    working = recs_df
    if "priority_rank" not in working.columns:
        working = working.with_columns(
            (pl.int_range(pl.len()).over("household_id") + 1).cast(pl.Int64).alias("priority_rank")
        )
    if "is_official_epm" not in working.columns:
        working = working.with_columns(pl.lit(True).alias("is_official_epm"))

    export_df = working.select(
        pl.col("household_id"),
        pl.col("priority_rank").cast(pl.Int64).alias("prioridad"),
        pl.col("offer_id").alias("codigo_producto"),
        pl.col("title").alias("producto"),
        pl.when(pl.col("is_official_epm"))
        .then(pl.lit("Oficial EPM"))
        .otherwise(pl.lit("Propuesta nueva (datos)"))
        .alias("origen_portafolio"),
        pl.col("category").alias("categoria"),
        pl.col("rule_reason").alias("justificacion_senales"),
        pl.col("trigger_signal_label").alias("senal_principal"),
        pl.col("saving_kwh_month").round(2).alias("ahorro_kwh_mes"),
        pl.col("saving_cop_month").round(2).alias("ahorro_cop_mes"),
        pl.col("peak_reduction_kw").round(4).alias("reduccion_pico_kw"),
        pl.col("projected_ice_delta").round(1).alias("delta_ice_proyectado"),
    ).sort(["household_id", "prioridad"])
    return export_df.write_csv()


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
        ("ice_score", 55.0),
        ("curva_punta", 55.0),
        ("carga_base", 55.0),
        ("calidad_electrica", None),
        ("segment", ""),
        ("bloque_diurno_pct", 35.0),
        ("pico_nocturno_pct", 20.0),
        ("tariff_risk_level", "bajo"),
        ("delinquency_probability", 0.0),
        ("days_overdue", 0),
        ("mora_interest_months", 0),
        ("short_spike_intensity", 0.0),
        ("reactive_intensity", 0.0),
        ("reactive_surcharge_total_cop", 0.0),
        ("reactive_ex_kwh", 0.0),
        ("solar_export_share", 0.0),
        ("solar_export_kwh", 0.0),
        ("voltage_outage_hours", 0),
        ("current_bill_cop", None),
        ("peak_kw", None),
    ):
        if opt_col not in suff.columns:
            if isinstance(default_val, str):
                dtype: pl.DataType = pl.String
            elif isinstance(default_val, int):
                dtype = pl.Int64
            else:
                dtype = pl.Float64
            suff = suff.with_columns(pl.lit(default_val, dtype=dtype).alias(opt_col))

    hh_prep = suff.select(
        "household_id",
        "monthly_kwh",
        "ice_score",
        "curva_punta",
        "carga_base",
        "calidad_electrica",
        "segment",
        "bloque_diurno_pct",
        "pico_nocturno_pct",
        "tariff_risk_level",
        "delinquency_probability",
        pl.col("days_overdue").fill_null(0).cast(pl.Int64),
        pl.col("mora_interest_months").fill_null(0).cast(pl.Int64),
        "short_spike_intensity",
        "reactive_intensity",
        "reactive_surcharge_total_cop",
        "reactive_ex_kwh",
        "solar_export_share",
        "solar_export_kwh",
        pl.col("voltage_outage_hours").fill_null(0).cast(pl.Int64),
        pl.when(pl.col("peak_kw").is_not_null() & (pl.col("peak_kw") > 0.0))
        .then(pl.col("peak_kw"))
        .otherwise((pl.col("monthly_kwh") / 720.0) * 1.45)
        .alias("_eff_peak_kw"),
        # Subsidy-aware effective tariff (avoids overstating COP savings in subsidized strata)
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
            | (pl.col("delinquency_probability").fill_null(0.0) >= 0.55)
            | (pl.col("days_overdue").fill_null(0) >= 15)
        ).alias("_is_vulnerable"),
    )

    offers_df = pl.DataFrame(
        [
            {
                "offer_id": offer.id,
                "title": offer.title,
                "category": offer.category,
                "is_official_epm": bool(offer.is_official_epm),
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

    match_expr = pl.lit(False)
    fit_expr = pl.lit(0.0)
    sig_key_expr = pl.lit("uso_general_punta")
    sig_lbl_expr = pl.lit("Señal: Consumo en ventana punta")
    reason_expr = pl.lit("Acción preventiva de respaldo para suavizar el consumo en ventana punta.")

    for rule_name in ALL_RULE_NAMES:
        cond, fit_bonus, sk, sl, r_expr = _offer_match_expr(rule_name)
        is_rule = pl.col("eligibility_rule") == rule_name
        match_expr = pl.when(is_rule).then(cond).otherwise(match_expr)
        fit_expr = pl.when(is_rule & cond).then(fit_bonus).otherwise(fit_expr)
        sig_key_expr = pl.when(is_rule & cond).then(pl.lit(sk)).otherwise(sig_key_expr)
        sig_lbl_expr = pl.when(is_rule & cond).then(pl.lit(sl)).otherwise(sig_lbl_expr)
        reason_expr = pl.when(is_rule & cond).then(r_expr).otherwise(reason_expr)

    evaluated = (
        crossed.with_columns(
            match_expr.alias("_matched"),
            fit_expr.alias("_fit_bonus"),
            sig_key_expr.alias("trigger_signal"),
            sig_lbl_expr.alias("trigger_signal_label"),
            reason_expr.alias("rule_reason"),
        )
        .with_columns(
            pl.when(pl.col("_matched")).then(1.0).otherwise(0.85).alias("_scale_m"),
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
                (pl.col("_mid_saving_pct") * 22.0 + pl.col("_peak_shift_pct") * 18.0).clip(
                    0.0, 12.0
                )
            )
            .otherwise(
                (pl.col("_mid_saving_pct") * 18.0 + pl.col("_peak_shift_pct") * 14.0).clip(0.0, 8.5)
            )
            .alias("_raw_ice_delta"),
        )
        .with_columns(
            (pl.col("_raw_saving_kwh") * pl.col("_eff_tariff")).alias("_raw_saving_cop"),
        )
        .with_columns(
            # Logarithmic-bounded CAPEX dampening so viable solar/batteries are not drowned out
            # by $0 items, while vulnerable households still strongly favor $0/low-CAPEX relief
            # (exception: existing solar prosumers upgrading to SOLAR_BATERIAS).
            (
                pl.col("_fit_bonus")
                + (pl.col("_raw_saving_cop") / 8_000.0).clip(0.0, 12.0)
                + (pl.col("_raw_peak_red") * 14.0).clip(0.0, 6.0)
                + pl.when(pl.col("is_official_epm")).then(2.5).otherwise(0.0)
                - pl.when(
                    pl.col("_is_vulnerable")
                    & (pl.col("estimated_cost_cop") >= 1_000_000)
                    & ~(
                        (pl.col("eligibility_rule") == "solar_baterias_almacenamiento")
                        & (pl.col("solar_export_share") > 0.005)
                    )
                )
                .then(12.0)
                .when(pl.col("_is_vulnerable") & (pl.col("estimated_cost_cop") > 0))
                .then(3.5)
                .otherwise((pl.col("estimated_cost_cop") / 2_500_000.0).clip(0.0, 3.0))
                - pl.when(pl.col("_matched")).then(0.0).otherwise(6.0)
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

    # Keep all matched offers + fallback up to >=2 options per household, capped at MAX 3
    ranked = (
        evaluated.join(matched_counts, on="household_id", how="left")
        .with_columns(pl.col("_n_matched").fill_null(0))
        .sort(
            ["household_id", "_matched", "_priority_score", "is_official_epm", "_catalog_order"],
            descending=[False, True, True, True, False],
        )
        .with_columns(pl.int_range(pl.len()).over("household_id").alias("_hh_rank"))
        .filter(pl.col("_matched") | ((pl.col("_n_matched") < 2) & (pl.col("_hh_rank") < 2)))
        .filter(pl.col("_hh_rank") < MAX_OFFERS_PER_HOUSEHOLD)
        # Apply overlap dampening when multiple offers target the same trigger_signal or category
        .with_columns(
            pl.int_range(pl.len()).over(["household_id", "trigger_signal"]).alias("_sig_dup_idx"),
            pl.int_range(pl.len()).over(["household_id", "category"]).alias("_cat_dup_idx"),
            (pl.col("_hh_rank") + 1).cast(pl.Int64).alias("priority_rank"),
        )
        .with_columns(
            pl.when((pl.col("_sig_dup_idx") > 0) | (pl.col("_cat_dup_idx") > 0))
            .then(OVERLAP_DAMPENING_FACTOR)
            .otherwise(1.0)
            .alias("_overlap_factor")
        )
        .select(
            "household_id",
            "priority_rank",
            "offer_id",
            "title",
            "category",
            "is_official_epm",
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
        .sort(["household_id", "priority_rank"])
    )

    if ranked.is_empty():
        return _empty_recommendations_df()
    return ranked
