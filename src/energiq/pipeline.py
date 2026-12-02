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
from energiq.analytics.recommendations import build_portfolio_csv_text, generate_recommendations
from energiq.analytics.segmentation import segment_households
from energiq.analytics.simulation import build_el_nino_scenarios_rows
from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES, OUTPUT_FILES
from energiq.features.ami_features import extract_ami_features
from energiq.ingestion.loader import load_raw_tables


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

    features_res = extract_ami_features(bundle.ami.frame, peak_hours=cfg.el_nino.peak_hours)
    customers_df = bundle.customers.collect() if bundle.customers is not None else None
    billing_df = bundle.billing.collect() if bundle.billing is not None else None
    notifications_df = bundle.notifications.collect() if bundle.notifications is not None else None
    open_arrears_df = bundle.open_arrears.collect() if bundle.open_arrears is not None else None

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
        saving_agg = recs_df.group_by("household_id").agg(
            pl.col("saving_kwh_month").sum().round(2).alias("potential_saving_kwh"),
            pl.col("saving_cop_month").sum().round(2).alias("potential_saving_cop"),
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
    assumptions = [
        f"Tarifa residencial de referencia: {cfg.el_nino.tariff_cop_per_kwh:,.0f} COP/kWh.",
        f"Ventana punta evaluada: {peak_start}–{peak_end}.",
        (
            "ICE calculado por pares sin sesgo de tamaño ni mezcla de mora; "
            "Riesgo Tarifario en eje separado."
        ),
        (
            "Usos finales Capa 1 (medido AMI 24h = 100%) alimentan modelos; "
            "Capa 2 es estimación orientativa."
        ),
        (
            f"Silhouette global de segmentación: {seg_res.global_silhouette} "
            f"(ARI {seg_res.stability_ari})."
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

    audit_metrics = {
        "dataset_mode": dataset_mode,
        "total_households": total_hh,
        "sufficient_households": sufficient_hh,
        "insufficient_households": insufficient_hh,
        "temporal_coverage_days": features_res.temporal_coverage_days,
        "active_subindices": ice_res.active_subindices,
        "has_power_quality": ice_res.has_power_quality,
        "peer_stratification_used": ice_res.peer_stratification_used,
        "sensitivity": ice_res.sensitivity,
        "silhouette_rows": seg_res.silhouette_rows,
        "silhouette_sweep": seg_res.silhouette_sweep,
        "payment_model": tariff_risk_res.model_metrics,
        "avg_nilm_coherence": avg_coherence,
        "correlations": corr_res.correlations,
        "key_findings": corr_res.key_findings,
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

    # Export official CSV deliverables atomically
    drop_cols = [
        c for c in ("end_use_layer2_json", "risk_drivers_json") if c in households_ice.columns
    ]
    ice_csv_path = outputs_dir / OUTPUT_FILES["ice_table"]
    _atomic_write_bytes(
        ice_csv_path,
        ("\ufeff" + households_ice.drop(drop_cols).write_csv()).encode("utf-8"),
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
    _atomic_write_bytes(nino_csv_path, ("\ufeff" + buf.getvalue()).encode("utf-8"))

    portfolio_csv_path = outputs_dir / OUTPUT_FILES["portfolio"]
    _atomic_write_bytes(
        portfolio_csv_path,
        ("\ufeff" + build_portfolio_csv_text(recs_df)).encode("utf-8"),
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
