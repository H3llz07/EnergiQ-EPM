"""Unified reproducible end-to-end pipeline connecting Block A and Block B analytics."""

import csv
import io
import json
import os
import tempfile
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import polars as pl

from energiq.analytics.correlations import compute_portfolio_correlations
from energiq.analytics.end_uses import estimate_end_uses_two_layers
from energiq.analytics.ice import compute_ice_scores
from energiq.analytics.recommendations import (
    MAX_HOUSEHOLD_SAVING_RATIO,
    build_portfolio_csv_text,
    generate_recommendations,
)
from energiq.analytics.segmentation import segment_households
from energiq.analytics.simulation import build_el_nino_scenarios_rows, simulate_el_nino
from energiq.analytics.tariff_risk import (
    CANCELADA_POLICY_ES,
    TARGET_DEFINITION_ES,
    evaluate_supervised_tariff_risk,
)
from energiq.audit.profiler import compute_billing_ami_reconciliation
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES, OUTPUT_FILES, sanitize_csv_text
from energiq.features.ami_features import extract_ami_features
from energiq.ingestion.loader import load_raw_tables

EXTERNAL_REFERENCES_2026: list[dict[str, str]] = [
    {
        "decision_area": "Meta individual, recargos >110% y exención PREPAGO El Niño",
        "entity": "CREG",
        "document": "Resoluciones CREG 101 120, 101 126 y 101 142 de 2026",
        "source_domain": "creg.gov.co",
        "year": "2026",
        "consulted_at": "2026-12-02",
        "justification": (
            "Define meta diaria (mediana 12 meses), bandas <90% / 90–110% / >110%, "
            "factores 1,30 (E1–E3) y 1,50 (E4–E6), y exención de recargo para PREPAGO."
        ),
    },
    {
        "decision_area": "Choque tarifario Base (+15%), umbral 130 kWh y subsidios",
        "entity": "EPM",
        "document": "Pliegos de Tarifas de Energía Eléctrica Antioquia 2026",
        "source_domain": "epm.com.co",
        "year": "2026",
        "consulted_at": "2026-12-02",
        "justification": (
            "Alza observada del CU Estrato 4 ene–oct 2026 (+15,4%: $859 a $991/kWh) "
            "y subsistencia de 130 kWh/mes (>1.000 m s. n. m.)."
        ),
    },
    {
        "decision_area": "Ventana punta del sistema (18:00–21:59) frente a espectro 24h",
        "entity": "XM (CND)",
        "document": "Informes de Operación del SIN y Administración del Mercado 2024–2025",
        "source_domain": "xm.com.co",
        "year": "2024–2025",
        "consulted_at": "2026-12-02",
        "justification": (
            "La demanda máxima del SIN ocurre en los periodos 19–22 (incluye pico nocturno 21h), "
            "mientras cada hogar conserva su pico propio en el espectro completo 24h."
        ),
    },
    {
        "decision_area": "Solar Comunitaria (VPP) y Autogeneración bidireccional",
        "entity": "CREG",
        "document": "Resoluciones CREG 101 072 de 2025 y CREG 174 de 2021",
        "source_domain": "creg.gov.co",
        "year": "2021–2025",
        "consulted_at": "2026-12-02",
        "justification": (
            "Habilita Comunidades Energéticas / agregación virtual sin cubierta propia "
            "y medición neta AGPE para Solar y Solar + Baterías."
        ),
    },
    {
        "decision_area": "Control y compensación de energía reactiva inductiva",
        "entity": "CREG",
        "document": "Resolución CREG 015 de 2018 (Cap. 12)",
        "source_domain": "creg.gov.co",
        "year": "2018 (vigente 2026)",
        "consulted_at": "2026-12-02",
        "justification": (
            "Penaliza excesos de reactiva inductiva >50% de la activa (Factor M) "
            "y respalda la oferta CONTROL_REACTIVA."
        ),
    },
    {
        "decision_area": "Bandas orientativas de usos finales residenciales (Capa 2 NILM)",
        "entity": "UPME / MinEnergía",
        "document": "PAI-PROURE 2022–2030 (Res. 40156) y Balance de Energía Útil (BEU)",
        "source_domain": "upme.gov.co",
        "year": "2022–2024",
        "consulted_at": "2026-12-02",
        "justification": (
            "Respalda los rangos de refrigeración base, ducha eléctrica de pico breve, "
            "motores e iluminación sin submedición."
        ),
    },
    {
        "decision_area": "Cohorte escalada 250.000 hogares y despliegue PREPAGO/AMI",
        "entity": "EPM / CREG",
        "document": "Informe de Gestión EPM 2024–2025 y Resolución CREG 101 001 de 2022",
        "source_domain": "epm.com.co",
        "year": "2022–2025",
        "consulted_at": "2026-12-02",
        "justification": (
            "250.000 hogares equivale a ~8,5% de ~2,9 M clientes EPM en Antioquia; "
            "Energía Prepago supera 330.000 usuarios."
        ),
    },
    {
        "decision_area": "Flexibilidad pico (12–32%) y reparto 65% traslado / 35% ahorro neto",
        "entity": "The Brattle Group & LBNL",
        "document": "Evaluaciones de Demand Response residencial, TOU y VPP",
        "source_domain": "brattle.com",
        "year": "2024–2025",
        "consulted_at": "2026-12-02",
        "justification": (
            "Sustenta reducciones conductuales/tecnológicas de pico y separación entre "
            "desplazamiento a valle (65%) y conservación neta (35%)."
        ),
    },
    {
        "decision_area": "Equivalencia hídrica de ahorro El Niño (Cadena Nare–Guatapé)",
        "entity": "XM / EPM / CAC",
        "document": "Especificación técnica y reservas útiles Embalse El Peñol–Guatapé",
        "source_domain": "xm.com.co",
        "year": "2024–2026",
        "consulted_at": "2026-12-02",
        "justification": (
            "4.096 GWh útiles sobre 1.070,21 Mm³ establecen factor de cadena 3,83 GWh/Mm³ "
            "para traducir GWh ahorrados a m³ de agua preservada."
        ),
    },
    {
        "decision_area": "Despacho térmico y emisiones evitadas en el SIN (tCO₂eq/MWh)",
        "entity": "UPME / XM",
        "document": "Resolución UPME 000085 de 2026 (Factores de Emisión del SIN 2024)",
        "source_domain": "upme.gov.co",
        "year": "2026",
        "consulted_at": "2026-12-02",
        "justification": (
            "Adopta 0,21742 tCO₂eq/MWh promedio SIN (+22,83% en El Niño 2024) y "
            "0,607 tCO₂eq/MWh de margen combinado para proyectos de eficiencia energética."
        ),
    },
]


@dataclass(frozen=True)
class PipelineSummary:
    dataset_mode: str
    total_households: int
    sufficient_households: int
    insufficient_households: int
    temporal_coverage_days: int
    has_power_quality: bool
    recommendations_count: int
    processed_dir: str
    outputs_dir: str


def _atomic_write_bytes(target: Path, payload: bytes) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def _atomic_write_parquet(df: pl.DataFrame, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=target.parent, prefix=f".{target.name}.", suffix=".tmp")
    os.close(fd)
    tmp_path = Path(tmp_name)
    try:
        df.write_parquet(tmp_path)
        os.replace(tmp_path, target)
    except Exception:
        if tmp_path.exists():
            tmp_path.unlink(missing_ok=True)
        raise


def run_full_pipeline(
    raw_dir: Path,
    config_dir: Path,
    processed_dir: Path,
    outputs_dir: Path,
    dataset_mode: str = "synthetic_demo",
) -> PipelineSummary:
    """Execute full reproducible ETL -> features -> analytics -> atomic artifacts & CSVs."""
    cfg = EnergiQConfig.load(config_dir)
    bundle = load_raw_tables(raw_dir, cfg.schema_mapping)

    customers_df = bundle.customers.collect() if bundle.customers is not None else None
    billing_df = bundle.billing.collect() if bundle.billing is not None else None
    notifications_df = bundle.notifications.collect() if bundle.notifications is not None else None
    open_arrears_df = bundle.open_arrears.collect() if bundle.open_arrears is not None else None

    features_res = extract_ami_features(
        bundle.ami.frame,
        peak_hours=cfg.el_nino.peak_hours,
        billing_df=billing_df,
    )
    billing_ami_reconciliation = compute_billing_ami_reconciliation(bundle.ami.frame, billing_df)

    ice_res = compute_ice_scores(features_res.household_features, customers=customers_df)
    seg_res = segment_households(ice_res.scores, features_res.hourly_profiles)

    base_preset = cfg.el_nino.presets.get("base")
    shock_pct = base_preset.tariff_increase_pct if base_preset else 0.15

    tariff_risk_res = evaluate_supervised_tariff_risk(
        billing_df=billing_df,
        features_df=seg_res.assignments,
        tariff_shock_pct=shock_pct,
        tariff_cop_per_kwh=cfg.el_nino.tariff_cop_per_kwh,
        notifications_df=notifications_df,
        open_arrears_df=open_arrears_df,
        ami_lf=bundle.ami.frame,
        peak_hours=tuple(cfg.el_nino.peak_hours),
    )
    tariff_risk_df = tariff_risk_res.scores

    with_risk = seg_res.assignments.join(tariff_risk_df, on="household_id", how="left")
    end_uses_df = estimate_end_uses_two_layers(
        features_df=with_risk,
        hourly_profiles=seg_res.hourly_profiles,
        proxies=cfg.end_use_proxies,
        peak_hours=tuple(cfg.el_nino.peak_hours),
        tariff_cop_per_kwh=cfg.el_nino.tariff_cop_per_kwh,
    )

    peak_kw_df = (
        seg_res.hourly_profiles.filter(pl.col("hour").is_in(cfg.el_nino.peak_hours))
        .group_by("household_id")
        .agg(pl.col("household_kwh").mean().round(4).alias("peak_kw"))
    )

    enriched = (
        with_risk.join(end_uses_df, on="household_id", how="left")
        .join(peak_kw_df, on="household_id", how="left")
        .with_columns(pl.col("peak_kw").fill_null(0.0))
    )

    recs_df = generate_recommendations(enriched, cfg.offers)
    if recs_df.is_empty():
        saving_agg = pl.DataFrame(
            schema={
                "household_id": pl.String,
                "potential_saving_kwh": pl.Float64,
                "potential_saving_cop": pl.Float64,
            }
        )
    else:
        hh_caps = enriched.select("household_id", "monthly_kwh", "current_bill_cop")
        saving_agg = (
            recs_df.join(hh_caps, on="household_id", how="left")
            .with_columns(
                pl.when(pl.col("monthly_kwh").fill_null(0.0) > 0.0)
                .then(
                    1.0
                    - (pl.col("saving_kwh_month") / pl.col("monthly_kwh")).clip(
                        0.0, MAX_HOUSEHOLD_SAVING_RATIO
                    )
                )
                .otherwise(1.0)
                .alias("_remain_frac")
            )
            .group_by("household_id")
            .agg(
                pl.col("monthly_kwh").first().fill_null(0.0).alias("_m_kwh"),
                pl.col("current_bill_cop").first().fill_null(0.0).alias("_bill_cop"),
                pl.col("_remain_frac").product().alias("_prod_remain"),
                pl.col("saving_kwh_month").sum().alias("_raw_sum_kwh"),
                pl.col("saving_cop_month").sum().alias("_raw_sum_cop"),
            )
            .with_columns(
                pl.min_horizontal(
                    pl.lit(MAX_HOUSEHOLD_SAVING_RATIO),
                    (1.0 - pl.col("_prod_remain")).clip(0.0, 1.0),
                ).alias("_eff_frac")
            )
            .with_columns(
                (pl.col("_m_kwh") * pl.col("_eff_frac")).round(2).alias("potential_saving_kwh")
            )
            .with_columns(
                pl.when(
                    (pl.col("_raw_sum_kwh") > 0.0)
                    & (pl.col("potential_saving_kwh") < pl.col("_raw_sum_kwh"))
                )
                .then(
                    pl.col("_raw_sum_cop")
                    * (pl.col("potential_saving_kwh") / pl.col("_raw_sum_kwh"))
                )
                .otherwise(pl.col("_raw_sum_cop"))
                .alias("_scaled_cop")
            )
            .with_columns(
                pl.when(pl.col("_bill_cop") > 0.0)
                .then(
                    pl.min_horizontal(
                        pl.col("_scaled_cop"),
                        pl.col("_bill_cop") * MAX_HOUSEHOLD_SAVING_RATIO,
                    )
                )
                .otherwise(pl.col("_scaled_cop"))
                .round(2)
                .alias("potential_saving_cop")
            )
            .select("household_id", "potential_saving_kwh", "potential_saving_cop")
        )

    households_ice = (
        enriched.join(saving_agg, on="household_id", how="left")
        .with_columns(
            pl.col("potential_saving_kwh").fill_null(0.0),
            pl.col("potential_saving_cop").fill_null(0.0),
        )
        .sort("household_id")
    )

    total_hh = households_ice.height
    sufficient_hh = int(households_ice.filter(pl.col("coverage_status") == "sufficient").height)
    insufficient_hh = total_hh - sufficient_hh

    peak_start = f"{min(cfg.el_nino.peak_hours):02d}:00"
    peak_end = f"{max(cfg.el_nino.peak_hours) + 1:02d}:00"
    has_notifications = notifications_df is not None and not notifications_df.is_empty()
    assumptions = [
        (
            f"Tarifa efectiva neta post-subsidio por hogar desde active_unit_cop * (1 - subsidio) "
            f"(fallback {cfg.el_nino.tariff_cop_per_kwh:,.0f} COP/kWh vs. CU pleno 2026 ~$991/kWh)."
        ),
        (
            f"Ventana punta SIN evaluada: {peak_start}–{peak_end}; el análisis de perfil "
            "considera el espectro completo 24h (hora pico personal por hogar)."
        ),
        (
            "ICE calculado por pares sin sesgo de tamaño ni mezcla de mora; "
            "Riesgo Tarifario en eje separado (umbral medio >= 35, alto >= 55)."
        ),
        (
            "Privacidad EPM: estrato, ubicación, tipo de vivienda y notificaciones no vienen en "
            "los 5 archivos; no se infieren ni inventan columnas ausentes."
        ),
        f"Salud de pago: {TARGET_DEFINITION_ES}",
        f"Política facturas 'Cancelada': {CANCELADA_POLICY_ES}",
        (
            "CREG 101 120: meta histórica sobre días completos (>=20h) previos a la ventana 30d; "
            "inmuebles con baja ocupación (<20% de meta) se excluyen de crédito."
        ),
        (
            "Usos finales Capa 1 (piso continuo 24h real, suma = 100%) alimentan modelos; "
            "Capa 2 es estimación orientativa."
        ),
        (
            f"Silhouette global de segmentación (k={seg_res.active_k}): "
            f"{seg_res.global_silhouette} (ARI {seg_res.stability_ari})."
        ),
    ]
    if not ice_res.has_power_quality:
        assumptions.append(
            "Columnas opcionales de reactiva/voltaje ausentes: "
            "calidad_electrica desactivada y pesos renormalizados."
        )
    assumptions.extend(ice_res.assumptions)

    suff_coherence = end_uses_df.join(
        households_ice.filter(pl.col("coverage_status") == "sufficient").select("household_id"),
        on="household_id",
        how="inner",
    )
    avg_coherence = (
        round(float(suff_coherence["coherence_score"].mean() or 0.0), 3)
        if not suff_coherence.is_empty()
        else 0.0
    )

    corr_res = compute_portfolio_correlations(
        households_df=households_ice,
        hourly_profiles_df=seg_res.hourly_profiles,
        notifications_df=notifications_df,
        peak_hours=tuple(cfg.el_nino.peak_hours),
    )

    base_sim = simulate_el_nino(
        households_df=households_ice,
        hourly_profiles_df=seg_res.hourly_profiles,
        params={"preset": "base"},
        config=cfg.el_nino,
        payment_model=tariff_risk_res.model_artifact,
    )
    suff_hh_df = households_ice.filter(pl.col("coverage_status") == "sufficient")
    total_suff_kwh = (
        float(suff_hh_df["monthly_kwh"].fill_null(0.0).sum()) if sufficient_hh > 0 else 0.0
    )
    total_pot_kwh = (
        float(suff_hh_df["potential_saving_kwh"].fill_null(0.0).sum()) if sufficient_hh > 0 else 0.0
    )
    total_pot_cop = (
        float(suff_hh_df["potential_saving_cop"].fill_null(0.0).sum()) if sufficient_hh > 0 else 0.0
    )
    outside_sin_cnt = (
        int(
            suff_hh_df.filter(
                ~pl.col("personal_peak_hour").is_in(list(cfg.el_nino.peak_hours))
            ).height
        )
        if "personal_peak_hour" in suff_hh_df.columns
        else 0
    )
    high_risk_cnt = int(suff_hh_df.filter(pl.col("tariff_risk_level") == "alto").height)
    mora_cop_risk = float(tariff_risk_res.model_metrics.get("mora_cop_at_risk") or 0.0)
    low_ice_df = suff_hh_df.filter(pl.col("ice_score").fill_null(100.0) < 60.0)
    low_ice_kwh = float(low_ice_df["potential_saving_kwh"].fill_null(0.0).sum())
    low_ice_cop = float(low_ice_df["potential_saving_cop"].fill_null(0.0).sum())
    creg_risk_cnt = int(base_sim.get("sample_creg_surcharge_households") or 0)
    pr_auc_val = tariff_risk_res.model_metrics.get("pr_auc") or 0.0

    pillar_impact_matrix = [
        {
            "pillar": "1. Perfiles de consumo (24h)",
            "finding": (
                f"{seg_res.active_k} perfiles conductuales "
                f"(Silhouette {seg_res.global_silhouette:.2f}); "
                f"{outside_sin_cnt}/{sufficient_hh} hogares tienen pico propio fuera de "
                f"{peak_start}–{peak_end}."
            ),
            "decision": (
                "Focalizar gestión por régimen horario 24h en vez de aplicar "
                "campañas únicas de noche."
            ),
            "energy_impact": (
                f"{total_suff_kwh:,.0f} kWh/mes caracterizados "
                f"({total_pot_kwh:,.1f} kWh/mes optimizables)"
            ),
            "money_impact_cop": f"${total_pot_cop:,.0f} COP/mes de oportunidad en la cohorte",
        },
        {
            "pillar": "2. Salud de pago (eje separado)",
            "finding": (
                f"{high_risk_cnt}/{sufficient_hh} hogares en riesgo tarifario alto; "
                f"AUC-PR OOF {pr_auc_val:.2f} sin fuga."
            ),
            "decision": (
                "Enrutar hogares vulnerables a Energía Prepago (exenta CREG 101 120) "
                "y alertas preventivas."
            ),
            "energy_impact": (
                f"{creg_risk_cnt}/{sufficient_hh} hogares superan 110% de su meta "
                "diaria CREG 101 120"
            ),
            "money_impact_cop": f"${mora_cop_risk:,.0f} COP/mes en cartera expuesta bajo choque",
        },
        {
            "pillar": "3. Índice ICE (0–100)",
            "finding": (
                f"{low_ice_df.height}/{sufficient_hh} hogares con ICE < 60 "
                "concentran brechas en curva punta y carga base."
            ),
            "decision": (
                "Priorizar visitas técnicas y reconversión térmica en hogares con "
                "ICE < 60 sin penalizar tamaño familiar."
            ),
            "energy_impact": f"{low_ice_kwh:,.1f} kWh/mes ahorrables en el subgrupo ICE < 60",
            "money_impact_cop": f"${low_ice_cop:,.0f} COP/mes de alivio directo en facturas",
        },
        {
            "pillar": "4. Usos finales NILM y Portafolio",
            "finding": (
                f"{recs_df.height} recomendaciones trazadas a las 5 señales NILM "
                f"y portafolio EPM 6+2 (coherencia {avg_coherence:.2f})."
            ),
            "decision": (
                "Desplegar ofertas priorizadas por señal dominante "
                "(Solar+Baterías, Reactiva, Prepago, EPM a tu puerta)."
            ),
            "energy_impact": (
                f"{total_pot_kwh:,.1f} kWh/mes ({total_pot_kwh * 12:,.0f} kWh/año en muestra)"
            ),
            "money_impact_cop": (
                f"${total_pot_cop:,.0f} COP/mes (${total_pot_cop * 12:,.0f} COP/año)"
            ),
        },
        {
            "pillar": "5. Estrategia y Simulador El Niño",
            "finding": (
                f"Escenario Base (+15% tarifa, 30% adopción) evita "
                f"{base_sim['cohort_avoided_peak_mw']} MW en punta y protege "
                f"{base_sim['protected_households_from_mora']:,} hogares en cohorte."
            ),
            "decision": (
                "Activar campaña de traslado a valle diurno (06:00–17:00) y migración a PREPAGO "
                "antes del pico de escasez."
            ),
            "energy_impact": (
                f"{base_sim['cohort_saved_gwh']} GWh en {cfg.el_nino.horizon_months} meses "
                "(250k hogares)"
            ),
            "money_impact_cop": (
                f"${base_sim['cohort_saved_cop']:,.0f} COP ahorrados + "
                f"${base_sim['creg_surcharge_cop_avoided']:,.0f} COP recargos CREG evitados"
            ),
        },
    ]

    audit_metrics = {
        "dataset_mode": dataset_mode,
        "total_households": total_hh,
        "sufficient_households": sufficient_hh,
        "insufficient_households": insufficient_hh,
        "temporal_coverage_days": features_res.temporal_coverage_days,
        "active_subindices": ice_res.active_subindices,
        "has_power_quality": ice_res.has_power_quality,
        "has_notifications": has_notifications,
        "active_k": int(seg_res.active_k),
        "peer_stratification_used": ice_res.peer_stratification_used,
        "sensitivity": ice_res.sensitivity,
        "silhouette_rows": seg_res.silhouette_rows,
        "silhouette_sweep": seg_res.silhouette_sweep,
        "payment_model": tariff_risk_res.model_metrics,
        "avg_nilm_coherence": avg_coherence,
        "correlations": corr_res.correlations,
        "key_findings": corr_res.key_findings,
        "billing_status_audit": dict(bundle.billing_status_audit or {}),
        "billing_ami_reconciliation": billing_ami_reconciliation,
        "pillar_impact_matrix": pillar_impact_matrix,
        "external_references": EXTERNAL_REFERENCES_2026,
        "assumptions": assumptions,
        "generated_at": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }

    float_cols = [name for name, dtype in households_ice.schema.items() if dtype == pl.Float64]
    households_ice = households_ice.with_columns([pl.col(c).round(6) for c in float_cols])

    _atomic_write_parquet(households_ice, processed_dir / ARTIFACT_FILES["households_ice"])
    _atomic_write_parquet(
        seg_res.hourly_profiles, processed_dir / ARTIFACT_FILES["hourly_profiles"]
    )
    _atomic_write_parquet(
        features_res.anomaly_events, processed_dir / ARTIFACT_FILES["anomaly_events"]
    )
    _atomic_write_parquet(recs_df, processed_dir / ARTIFACT_FILES["recommendations"])
    _atomic_write_bytes(
        processed_dir / ARTIFACT_FILES["payment_model"],
        (json.dumps(tariff_risk_res.model_artifact, indent=2, ensure_ascii=False) + "\n").encode(
            "utf-8"
        ),
    )
    _atomic_write_bytes(
        processed_dir / ARTIFACT_FILES["audit_metrics"],
        (json.dumps(audit_metrics, indent=2, ensure_ascii=False) + "\n").encode("utf-8"),
    )

    # Export official CSV deliverables atomically with formula-injection sanitization
    drop_cols = [
        c for c in ("end_use_layer2_json", "risk_drivers_json") if c in households_ice.columns
    ]
    ice_csv_path = outputs_dir / OUTPUT_FILES["ice_table"]
    _atomic_write_bytes(
        ice_csv_path,
        ("\ufeff" + sanitize_csv_text(households_ice.drop(drop_cols).write_csv())).encode("utf-8"),
    )

    nino_rows = build_el_nino_scenarios_rows(
        households_df=households_ice,
        hourly_profiles_df=seg_res.hourly_profiles,
        config=cfg.el_nino,
        payment_model=tariff_risk_res.model_artifact,
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(nino_rows)
    nino_csv_path = outputs_dir / OUTPUT_FILES["el_nino_scenarios"]
    _atomic_write_bytes(
        nino_csv_path,
        ("\ufeff" + sanitize_csv_text(buf.getvalue())).encode("utf-8"),
    )

    portfolio_csv_path = outputs_dir / OUTPUT_FILES["portfolio"]
    _atomic_write_bytes(
        portfolio_csv_path,
        ("\ufeff" + sanitize_csv_text(build_portfolio_csv_text(recs_df))).encode("utf-8"),
    )

    return PipelineSummary(
        dataset_mode=dataset_mode,
        total_households=total_hh,
        sufficient_households=sufficient_hh,
        insufficient_households=insufficient_hh,
        temporal_coverage_days=features_res.temporal_coverage_days,
        has_power_quality=ice_res.has_power_quality,
        recommendations_count=recs_df.height,
        processed_dir=str(processed_dir),
        outputs_dir=str(outputs_dir),
    )
