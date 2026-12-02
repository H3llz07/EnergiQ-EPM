"""Automated dataset quality profiler for raw EPM or synthetic tables."""

from pathlib import Path

import polars as pl
from pydantic import BaseModel

from energiq.config import SchemaMappingConfig
from energiq.features.ami_features import MIN_SUFFICIENT_HOURS
from energiq.ingestion.loader import load_raw_tables


class DataAuditReport(BaseModel):
    raw_dir: str
    ami_files: list[str]
    raw_rows: int
    clean_rows: int
    duplicate_rows: int
    null_active_kwh_rows: int
    negative_active_kwh_rows: int
    total_households: int
    sufficient_households: int
    insufficient_households: int
    temporal_start: str | None
    temporal_end: str | None
    temporal_coverage_days: int
    has_power_quality: bool
    available_optional_cols: list[str]
    missing_pct_by_col: dict[str, float]
    has_billing: bool
    has_customers: bool
    has_notifications: bool


def audit_raw_dataset(raw_dir: Path, mapping: SchemaMappingConfig) -> DataAuditReport:
    """Profile raw tables in raw_dir using configs/schema_mapping.yaml."""
    bundle = load_raw_tables(raw_dir, mapping)
    lf = bundle.ami.frame
    cols = lf.collect_schema().names()

    stats_lf = lf.select(
        pl.len().alias("_total_rows"),
        pl.col("timestamp").min().alias("_min_ts"),
        pl.col("timestamp").max().alias("_max_ts"),
        pl.col("timestamp").dt.date().n_unique().alias("_coverage_days"),
        *[pl.col(col).null_count().alias(f"_null_{col}") for col in cols],
    )
    hh_summary_lf = (
        lf.group_by("household_id")
        .agg(
            pl.len().alias("hours_observed"),
            pl.col("active_kwh").fill_null(0.0).sum().alias("total_kwh"),
        )
        .select(
            pl.len().alias("total_hh"),
            ((pl.col("hours_observed") >= MIN_SUFFICIENT_HOURS) & (pl.col("total_kwh") > 0.0))
            .sum()
            .cast(pl.Int64)
            .alias("sufficient_hh"),
        )
    )

    stats_df, hh_summary_df = pl.collect_all([stats_lf, hh_summary_lf])
    stats_row = stats_df.row(0, named=True)

    total_rows = int(stats_row["_total_rows"])
    missing_pct = {
        col: (
            round((int(stats_row[f"_null_{col}"]) / total_rows) * 100.0, 2)
            if total_rows > 0
            else 0.0
        )
        for col in cols
    }

    if total_rows == 0:
        return DataAuditReport(
            raw_dir=str(raw_dir),
            ami_files=list(bundle.ami.audit.source_files),
            raw_rows=bundle.ami.audit.raw_rows,
            clean_rows=0,
            duplicate_rows=bundle.ami.audit.duplicate_rows,
            null_active_kwh_rows=bundle.ami.audit.null_active_kwh_rows,
            negative_active_kwh_rows=bundle.ami.audit.negative_active_kwh_rows,
            total_households=0,
            sufficient_households=0,
            insufficient_households=0,
            temporal_start=None,
            temporal_end=None,
            temporal_coverage_days=0,
            has_power_quality=bundle.ami.audit.has_power_quality,
            available_optional_cols=list(bundle.ami.audit.available_optional_cols),
            missing_pct_by_col=missing_pct,
            has_billing=bundle.billing is not None,
            has_customers=bundle.customers is not None,
            has_notifications=bundle.notifications is not None,
        )

    min_ts = stats_row["_min_ts"]
    max_ts = stats_row["_max_ts"]
    coverage_days = int(stats_row["_coverage_days"])

    hh_summary = (
        hh_summary_df.row(0, named=True)
        if not hh_summary_df.is_empty()
        else {"total_hh": 0, "sufficient_hh": 0}
    )
    total_hh = int(hh_summary["total_hh"])
    sufficient_hh = int(hh_summary["sufficient_hh"])
    insufficient_hh = total_hh - sufficient_hh

    return DataAuditReport(
        raw_dir=str(raw_dir),
        ami_files=list(bundle.ami.audit.source_files),
        raw_rows=bundle.ami.audit.raw_rows,
        clean_rows=bundle.ami.audit.clean_rows,
        duplicate_rows=bundle.ami.audit.duplicate_rows,
        null_active_kwh_rows=bundle.ami.audit.null_active_kwh_rows,
        negative_active_kwh_rows=bundle.ami.audit.negative_active_kwh_rows,
        total_households=total_hh,
        sufficient_households=sufficient_hh,
        insufficient_households=insufficient_hh,
        temporal_start=min_ts.strftime("%Y-%m-%dT%H:%M:%S") if min_ts is not None else None,
        temporal_end=max_ts.strftime("%Y-%m-%dT%H:%M:%S") if max_ts is not None else None,
        temporal_coverage_days=coverage_days,
        has_power_quality=bundle.ami.audit.has_power_quality,
        available_optional_cols=list(bundle.ami.audit.available_optional_cols),
        missing_pct_by_col=missing_pct,
        has_billing=bundle.billing is not None,
        has_customers=bundle.customers is not None,
        has_notifications=bundle.notifications is not None,
    )
