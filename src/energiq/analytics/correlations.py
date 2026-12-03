"""Portfolio Spearman correlations and executive findings for methodology audit."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import polars as pl
from scipy.stats import spearmanr

MIN_SAMPLE_SIZE = 5


@dataclass(frozen=True)
class CorrelationAuditResult:
    correlations: list[dict[str, Any]]
    key_findings: list[dict[str, Any]]


def _classify_strength(abs_rho: float) -> str:
    if abs_rho >= 0.50:
        return "fuerte"
    if abs_rho >= 0.30:
        return "moderada"
    if abs_rho >= 0.15:
        return "debil"
    return "nula"


def _classify_direction(rho: float) -> str:
    if rho >= 0.15:
        return "positiva"
    if rho <= -0.15:
        return "negativa"
    return "neutra"


def _safe_spearman(x_vals: np.ndarray, y_vals: np.ndarray) -> tuple[float, float | None, int]:
    """Compute Spearman rho without NaNs or warnings on constant/degenerate inputs."""
    mask = np.isfinite(x_vals) & np.isfinite(y_vals)
    x_clean = x_vals[mask]
    y_clean = y_vals[mask]
    n = int(x_clean.size)
    if n < MIN_SAMPLE_SIZE or np.std(x_clean) <= 1e-12 or np.std(y_clean) <= 1e-12:
        return 0.0, None, n

    stat = spearmanr(x_clean, y_clean)
    rho = float(stat.statistic)
    p_val = float(stat.pvalue)
    if not np.isfinite(rho):
        return 0.0, None, n
    clean_p = round(p_val, 6) if np.isfinite(p_val) else None
    return round(rho, 4), clean_p, n


def _build_correlation_copy(
    key: str,
    var_x_label: str,
    var_y_label: str,
    rho: float,
    p_value: float | None,
    q_value: float | None,
    sample_n: int,
    strength: str,
    direction: str,
    has_data: bool,
    peak_window_text: str = "18:00 y 22:00",
) -> tuple[str, str]:
    """Generate clear neutral-Spanish headline and interpretation per correlation axis."""
    if not has_data or p_value is None:
        if key == "notifications_vs_mora":
            return (
                "Sin variación suficiente de notificaciones para correlacionar mora",
                (
                    "La tabla de notificaciones no está disponible o no presenta varianza "
                    "entre hogares suficientes; no se infieren asociaciones artificiales."
                ),
            )
        return (
            f"Sin variación suficiente entre {var_x_label.lower()} y {var_y_label.lower()}",
            (
                "Una de las métricas evaluadas es constante en la cohorte suficiente actual, "
                "por lo que no existe dispersión para estimar tendencia."
            ),
        )

    abs_rho = abs(rho)
    is_nominal_sig = p_value < 0.05
    is_fdr_sig = q_value is not None and q_value < 0.10
    q_text = f", q = {q_value:.3f} BH-FDR" if q_value is not None else ""

    if key == "peak_vs_ice":
        structural_note = (
            " Nota metodológica: existe dependencia estructural porque curva_punta "
            "aporta 35% del peso base del ICE."
        )
        if not is_nominal_sig:
            return (
                f"Asociación no significativa entre consumo en punta e ICE (ρ = {rho:.2f})",
                (
                    f"La tendencia observada (p = {p_value:.3f}{q_text}) no alcanza significancia "
                    "estadística en la cohorte actual." + structural_note
                ),
            )
        if rho <= -0.15:
            if not is_fdr_sig:
                return (
                    f"Tendencia nominal inversa entre consumo en punta e ICE (ρ = {rho:.2f})",
                    (
                        f"Se observa una tendencia {strength} inversa nominal (p = {p_value:.3f}), "
                        f"pero no supera el ajuste por pruebas múltiples ({q_text.lstrip(', ')}) "
                        f"con n = {sample_n}." + structural_note
                    ),
                )
            return (
                f"Mayor consumo en punta reduce el ICE (ρ = {rho:.2f})",
                (
                    f"Se observa una relación {strength} inversa: concentrar energía entre "
                    f"{peak_window_text} penaliza el desempeño relativo frente a pares "
                    f"(p = {p_value:.3f}{q_text})." + structural_note
                ),
            )
        return (
            f"El consumo en punta no explica por sí solo la variación del ICE (ρ = {rho:.2f})",
            (
                "Otros subíndices como estabilidad diaria o carga base nocturna dominan "
                "el ordenamiento en esta cohorte." + structural_note
            ),
        )

    if key == "size_invariance_kwh_vs_ice":
        if abs_rho < 0.25:
            return (
                f"El ICE es independiente del tamaño del hogar (ρ = {rho:.2f})",
                (
                    "La ausencia de correlación relevante (|ρ| < 0,25) confirma que el índice "
                    "evalúa comportamiento horario relativo sin castigar hogares numerosos."
                ),
            )
        if not is_nominal_sig:
            return (
                f"Tendencia {strength} no concluyente entre consumo mensual e ICE (ρ = {rho:.2f})",
                (
                    f"Con n = {sample_n} y p = {p_value:.3f}{q_text} no se alcanza significancia "
                    "formal, pero la magnitud observada (|ρ| ≥ 0,25) impide concluir independencia "
                    "plena; conviene validar en cohortes más amplias con estratificación activa."
                ),
            )
        return (
            f"Asociación {strength} entre consumo total mensual e ICE (ρ = {rho:.2f})",
            (
                f"Se detecta asociación (p = {p_value:.3f}{q_text}); conviene revisar la "
                "estratificación por pares y el balance de subíndices en cohortes con alta "
                "dispersión de kWh."
            ),
        )

    if not is_nominal_sig and key != "ice_vs_tariff_risk_separation":
        return (
            f"Asociación no significativa: {var_x_label.lower()} vs. "
            f"{var_y_label.lower()} (ρ = {rho:.2f})",
            (
                f"La correlación observada (p = {p_value:.3f}{q_text}) no supera el umbral de "
                "significancia estadística (p < 0.05) en esta cohorte."
            ),
        )

    if is_nominal_sig and not is_fdr_sig and key != "ice_vs_tariff_risk_separation":
        return (
            (
                f"Tendencia nominal no confirmada por FDR: {var_x_label.lower()} vs. "
                f"{var_y_label.lower()} (ρ = {rho:.2f})"
            ),
            (
                f"Aunque p = {p_value:.3f} es menor a 0.05, no sostiene significancia tras "
                f"corrección Benjamini-Hochberg ({q_text.lstrip(', ')}) con n = {sample_n}."
            ),
        )

    if key == "mora_vs_peak":
        if rho >= 0.15:
            return (
                f"La concentración en ventana punta acompaña mayor riesgo de mora (ρ = {rho:.2f})",
                (
                    f"Relación {strength} positiva entre demanda vespertina y probabilidad "
                    "de atraso; respalda ofertas de desplazamiento de carga."
                ),
            )
        return (
            f"Riesgo de pago desacoplado de la concentración punta (ρ = {rho:.2f})",
            (
                "La probabilidad de mora responde principalmente a variables de facturación "
                "previa y subsidio en esta cohorte."
            ),
        )

    if key == "ice_vs_tariff_risk_separation":
        if abs_rho < 0.30:
            return (
                (
                    "Ejes separados: ICE y Riesgo Tarifario aportan señal independiente "
                    f"(ρ = {rho:.2f})"
                ),
                (
                    "Mantener el riesgo de pago fuera del ICE evita mezclar desempeño "
                    "técnico con vulnerabilidad económica."
                ),
            )
        return (
            f"Alineación {strength} entre eficiencia ICE y menor riesgo tarifario (ρ = {rho:.2f})",
            (
                "Aunque ambos ejes se miden por separado, los hogares más eficientes "
                f"exhiben menor exposición proyectada (dirección {direction})."
            ),
        )

    if key == "nilm_base_vs_coherence":
        if rho >= 0.15:
            return (
                f"Mayor carga base estable eleva la coherencia NILM (ρ = {rho:.2f})",
                (
                    "Perfiles con consumo basal definido permiten reconstruir la curva "
                    "de 24 horas con menor error L1 sin submedición."
                ),
            )
        return (
            f"Coherencia NILM estable frente al peso de carga base (ρ = {rho:.2f})",
            (
                "La reconstrucción horaria mantiene fidelidad homogénea en distintos "
                "niveles de carga base nocturna."
            ),
        )

    if key == "nilm_spikes_vs_volatility":
        if rho >= 0.15:
            return (
                (
                    "Señales de picos y reactiva se asocian con mayor volatilidad diaria "
                    f"(ρ = {rho:.2f})"
                ),
                (
                    f"Relación {strength} positiva: las variaciones abruptas entre días "
                    "se reflejan en el componente de picos de Capa 1."
                ),
            )
        return (
            f"Picos NILM sin correlación directa con volatilidad interdiaria (ρ = {rho:.2f})",
            (
                "Los eventos de pico ocurren de forma regular dentro del día sin alterar "
                "sustancialmente el coeficiente de variación."
            ),
        )

    if key == "notifications_vs_mora":
        if rho >= 0.15:
            return (
                (
                    "Mayor frecuencia de notificaciones coincide con mayor riesgo de mora "
                    f"(ρ = {rho:.2f})"
                ),
                (
                    f"Relación {strength} positiva: las alertas previas concentran hogares "
                    "que requieren alivio tarifario preventivo."
                ),
            )
        return (
            f"Notificaciones sin asociación lineal directa con mora (ρ = {rho:.2f})",
            (
                "Las alertas registradas cubren múltiples perfiles y no discriminan "
                "riesgo de pago por sí solas."
            ),
        )

    return (
        f"Asociación {strength} entre {var_x_label} y {var_y_label} (ρ = {rho:.2f})",
        (
            f"Correlación de Spearman {direction} evaluada sobre "
            f"{var_x_label.lower()} y {var_y_label.lower()}."
        ),
    )


def _build_key_findings(
    suff_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame,
    peak_hours: tuple[int, ...],
    has_notifications: bool,
    sep_rho: float,
) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    suff_ids = suff_df.select("household_id")

    # 1. Hourly profile concentration
    prof_suff = hourly_profiles_df.join(suff_ids, on="household_id", how="inner")
    if not prof_suff.is_empty():
        hourly_agg = (
            prof_suff.group_by("hour")
            .agg(pl.col("household_kwh").sum().alias("total_kwh"))
            .sort("hour")
        )
        max_row = hourly_agg.sort("total_kwh", descending=True).row(0, named=True)
        min_row = hourly_agg.sort("total_kwh", descending=False).row(0, named=True)
        peak_h = int(max_row["hour"])
        peak_kwh = float(max_row["total_kwh"])
        valley_kwh = max(float(min_row["total_kwh"]), 1e-6)
        ratio = peak_kwh / valley_kwh
        total_day_kwh = max(float(hourly_agg["total_kwh"].sum()), 1e-6)
        peak_win_kwh = float(
            hourly_agg.filter(pl.col("hour").is_in(list(peak_hours)))["total_kwh"].sum()
        )
        peak_win_pct = (peak_win_kwh / total_day_kwh) * 100.0
        p_start = min(peak_hours)
        p_end = max(peak_hours) + 1
        unit_tariff = 770.0
        if "active_unit_cop" in suff_df.columns:
            valid_units = suff_df.filter(
                pl.col("active_unit_cop").is_not_null() & (pl.col("active_unit_cop") > 0.0)
            )
            if not valid_units.is_empty():
                unit_tariff = float(valid_units["active_unit_cop"].median() or 770.0)
        peak_month_kwh = peak_win_kwh * 30.0
        peak_month_cop = peak_month_kwh * unit_tariff
        findings.append(
            {
                "key": "hourly_peak_concentration",
                "dimension": "hora",
                "headline": f"Hora crítica a las {peak_h:02d}:00 ({ratio:.1f}x sobre el valle)",
                "detail": (
                    f"La ventana punta ({p_start:02d}:00–{p_end:02d}:00) concentra "
                    f"{peak_win_pct:.1f}% del consumo diario medido "
                    f"({peak_month_kwh:,.0f} kWh/mes, ~${peak_month_cop:,.0f} COP/mes "
                    "expuestos en punta)."
                ),
                "metric_label": "Relación pico / valle",
                "metric_value": f"{ratio:.1f}x",
            }
        )

    # 2. Segment gap (highest risk/lowest ICE vs most efficient)
    risk_col = (
        "delinquency_probability"
        if "delinquency_probability" in suff_df.columns
        else "tariff_risk_score"
    )
    seg_stats = (
        suff_df.group_by("segment", "segment_label")
        .agg(
            pl.len().alias("count"),
            pl.col("ice_score").mean().alias("avg_ice"),
            pl.col(risk_col).mean().alias("avg_risk"),
        )
        .filter(pl.col("count") > 0)
        .sort("avg_ice")
    )
    if seg_stats.height >= 2:
        low_seg = seg_stats.row(0, named=True)
        high_seg = seg_stats.row(seg_stats.height - 1, named=True)
        low_ice = float(low_seg["avg_ice"] or 0.0)
        high_ice = float(high_seg["avg_ice"] or 0.0)
        ice_gap = high_ice - low_ice
        low_lbl = str(low_seg["segment_label"])
        high_lbl = str(high_seg["segment_label"])
        findings.append(
            {
                "key": "segment_gap",
                "dimension": "segmento",
                "headline": f"Brecha de {ice_gap:.1f} pts ICE entre {high_lbl} y {low_lbl}",
                "detail": (
                    f"El segmento «{low_lbl}» promedia ICE {low_ice:.1f} "
                    f"frente a {high_ice:.1f} en «{high_lbl}»."
                ),
                "metric_label": "Brecha ICE",
                "metric_value": f"{ice_gap:.1f} pts",
            }
        )
    elif seg_stats.height == 1:
        only_seg = seg_stats.row(0, named=True)
        only_ice = float(only_seg["avg_ice"] or 0.0)
        findings.append(
            {
                "key": "segment_gap",
                "dimension": "segmento",
                "headline": f"Cohorte concentrada en {only_seg['segment_label']}",
                "detail": (
                    f"Los {only_seg['count']} hogares suficientes pertenecen al mismo "
                    f"perfil operativo (ICE medio {only_ice:.1f})."
                ),
                "metric_label": "ICE promedio",
                "metric_value": f"{only_ice:.1f}",
            }
        )

    # 3. Notifications or axis separation
    if has_notifications and "_notif_count" in suff_df.columns:
        with_n = suff_df.filter(pl.col("_notif_count") > 0)
        without_n = suff_df.filter(pl.col("_notif_count") == 0)
        if not with_n.is_empty() and not without_n.is_empty():
            mora_with = float(with_n[risk_col].mean() or 0.0)
            mora_without = float(without_n[risk_col].mean() or 0.0)
            if risk_col == "delinquency_probability":
                diff_pp = (mora_with - mora_without) * 100.0
                val_str = f"{mora_with * 100.0:.1f}% vs {mora_without * 100.0:.1f}%"
                detail = (
                    f"Hogares con alertas previas registran {diff_pp:+.1f} pp de "
                    f"probabilidad de mora frente a hogares sin notificaciones "
                    f"({with_n.height} vs {without_n.height} medidores)."
                )
            else:
                val_str = f"{mora_with:.1f} vs {mora_without:.1f}"
                detail = (
                    f"Puntaje medio de riesgo tarifario en hogares notificados "
                    f"({with_n.height}) frente a no notificados ({without_n.height})."
                )
            findings.append(
                {
                    "key": "notifications_vs_no_notifications",
                    "dimension": "notificaciones",
                    "headline": "Contraste de riesgo según historial de notificaciones",
                    "detail": detail,
                    "metric_label": "Con vs. sin alertas",
                    "metric_value": val_str,
                }
            )
            return findings

    findings.append(
        {
            "key": "axis_separation_summary",
            "dimension": "mora_riesgo",
            "headline": f"Ejes ICE y Riesgo Tarifario auditados por separado (ρ = {sep_rho:.2f})",
            "detail": (
                "El índice de comportamiento energético (ICE) y la exposición tarifaria "
                "se calculan en ejes independientes para evitar sesgos socioeconómicos."
            ),
            "metric_label": "Spearman ICE vs. Riesgo",
            "metric_value": f"{sep_rho:.2f}",
        }
    )
    return findings


def compute_portfolio_correlations(
    households_df: pl.DataFrame,
    hourly_profiles_df: pl.DataFrame,
    notifications_df: pl.DataFrame | None = None,
    peak_hours: tuple[int, ...] = (18, 19, 20, 21),
) -> CorrelationAuditResult:
    """Compute Spearman correlations and clear findings over sufficient households."""
    suff = households_df.filter(pl.col("coverage_status") == "sufficient")
    if suff.height < MIN_SAMPLE_SIZE:
        return CorrelationAuditResult(correlations=[], key_findings=[])

    has_notifications = notifications_df is not None and not notifications_df.is_empty()
    if has_notifications and notifications_df is not None:
        notif_counts = notifications_df.group_by("household_id").agg(
            pl.len().cast(pl.Float64).alias("_notif_count")
        )
        suff = suff.join(notif_counts, on="household_id", how="left").with_columns(
            pl.col("_notif_count").fill_null(0.0)
        )
    else:
        suff = suff.with_columns(pl.lit(0.0).alias("_notif_count"))

    mora_col = (
        "delinquency_probability"
        if "delinquency_probability" in suff.columns
        else "tariff_risk_score"
    )
    mora_label = (
        "Probabilidad de mora" if mora_col == "delinquency_probability" else "Riesgo tarifario"
    )

    specs = [
        (
            "peak_vs_ice",
            "consumo_hora",
            "peak_share",
            "Consumo en punta (%)",
            "ice_score",
            "ICE (0–100)",
        ),
        (
            "size_invariance_kwh_vs_ice",
            "consumo_hora",
            "monthly_kwh",
            "Consumo mensual (kWh)",
            "ice_score",
            "ICE (0–100)",
        ),
        (
            "mora_vs_peak",
            "mora_riesgo",
            "peak_share",
            "Consumo en punta (%)",
            mora_col,
            mora_label,
        ),
        (
            "ice_vs_tariff_risk_separation",
            "mora_riesgo",
            "ice_score",
            "ICE (0–100)",
            "tariff_risk_score",
            "Riesgo tarifario (0–100)",
        ),
        (
            "nilm_base_vs_coherence",
            "senales_nilm",
            "carga_base_pct",
            "Carga base continua 24h (%)",
            "coherence_score",
            "Coherencia NILM",
        ),
        (
            "nilm_spikes_vs_volatility",
            "senales_nilm",
            "componente_reactiva_o_picos_pct",
            "Picos y reactiva (%)",
            "volatility_cv",
            "Volatilidad diaria (CV)",
        ),
    ]
    if has_notifications:
        specs.append(
            (
                "notifications_vs_mora",
                "notificaciones",
                "_notif_count",
                "Notificaciones recibidas",
                mora_col,
                mora_label,
            )
        )

    correlations: list[dict[str, Any]] = []
    sep_rho = 0.0
    cols_set = set(suff.columns)

    raw_entries: list[dict[str, Any]] = []
    for key, category, var_x, var_x_label, var_y, var_y_label in specs:
        if var_x in cols_set and var_y in cols_set:
            x_arr = suff[var_x].cast(pl.Float64).to_numpy()
            y_arr = suff[var_y].cast(pl.Float64).to_numpy()
            rho, p_val, sample_n = _safe_spearman(x_arr, y_arr)
            has_data = p_val is not None
        else:
            rho, p_val, sample_n, has_data = 0.0, None, suff.height, False

        strength = _classify_strength(abs(rho))
        direction = _classify_direction(rho)
        if key == "ice_vs_tariff_risk_separation":
            sep_rho = rho

        raw_entries.append(
            {
                "key": key,
                "category": category,
                "var_x": var_x,
                "var_x_label": var_x_label,
                "var_y": var_y,
                "var_y_label": var_y_label,
                "method": "spearman",
                "coefficient": rho,
                "p_value": p_val,
                "q_value": None,
                "strength": strength,
                "direction": direction,
                "sample_size": sample_n,
                "_has_data": has_data,
            }
        )

    # Benjamini-Hochberg FDR adjustment BEFORE generating interpretive copy
    valid_indices = [idx for idx, item in enumerate(raw_entries) if item["p_value"] is not None]
    m_tests = len(valid_indices)
    if m_tests > 0:
        ranked = sorted(valid_indices, key=lambda idx: float(raw_entries[idx]["p_value"]))
        raw_q = [0.0] * m_tests
        for rank_pos, orig_idx in enumerate(ranked, start=1):
            p_v = float(raw_entries[orig_idx]["p_value"])
            raw_q[rank_pos - 1] = min(1.0, p_v * m_tests / rank_pos)
        for pos in range(m_tests - 2, -1, -1):
            raw_q[pos] = min(raw_q[pos], raw_q[pos + 1])
        for rank_pos, orig_idx in enumerate(ranked):
            raw_entries[orig_idx]["q_value"] = round(raw_q[rank_pos], 6)

    peak_win_text = (
        f"{min(peak_hours):02d}:00 y {max(peak_hours) + 1:02d}:00"
        if peak_hours
        else "18:00 y 22:00"
    )
    for entry in raw_entries:
        has_data = bool(entry.pop("_has_data"))
        headline, interpretation = _build_correlation_copy(
            key=str(entry["key"]),
            var_x_label=str(entry["var_x_label"]),
            var_y_label=str(entry["var_y_label"]),
            rho=float(entry["coefficient"]),
            p_value=entry["p_value"],
            q_value=entry["q_value"],
            sample_n=int(entry["sample_size"]),
            strength=str(entry["strength"]),
            direction=str(entry["direction"]),
            has_data=has_data,
            peak_window_text=peak_win_text,
        )
        entry["headline"] = headline
        entry["interpretation"] = interpretation
        correlations.append(entry)

    key_findings = _build_key_findings(
        suff_df=suff,
        hourly_profiles_df=hourly_profiles_df,
        peak_hours=peak_hours,
        has_notifications=has_notifications,
        sep_rho=sep_rho,
    )
    return CorrelationAuditResult(correlations=correlations, key_findings=key_findings)
