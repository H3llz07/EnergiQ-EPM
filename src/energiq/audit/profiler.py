"""Automated dataset quality profiler for raw EPM or synthetic tables."""

from typing import Any

import polars as pl
from pydantic import BaseModel, Field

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
    billing_status_audit: dict[str, Any] = Field(default_factory=dict)
    temporal_alignment: dict[str, Any] = Field(default_factory=dict)
    billing_ami_reconciliation: dict[str, Any] = Field(default_factory=dict)


def compute_billing_ami_reconciliation(
    ami_lf: pl.LazyFrame | pl.DataFrame,
    billing_df: pl.DataFrame | None,
) -> dict[str, Any]:
    """Compare billed active kWh per cycle against summed hourly AMI readings."""
    empty_res: dict[str, Any] = {
        "cycles_compared": 0,
        "median_ratio": None,
        "p25_ratio": None,
        "p75_ratio": None,
        "mean_abs_diff_pct": None,
        "note": "Sin columna billed_kwh disponible para conciliación directa ciclo vs. AMI.",
    }
    if billing_df is None or billing_df.is_empty():
        return empty_res
    if not {"household_id", "billing_period", "billed_kwh"}.issubset(set(billing_df.columns)):
        return empty_res

    valid_bills = (
        billing_df.with_columns(
            pl.col("billed_kwh").cast(pl.Float64, strict=False).alias("_billed_kwh"),
            pl.col("billing_period").cast(pl.String).str.slice(0, 7).alias("_ym"),
        )
        .filter(pl.col("_billed_kwh").is_not_null() & (pl.col("_billed_kwh") > 0.0))
        .group_by(["household_id", "_ym"])
        .agg(pl.col("_billed_kwh").sum().alias("_billed_kwh"))
    )
    if valid_bills.is_empty():
        return empty_res

    lf = ami_lf.lazy() if isinstance(ami_lf, pl.DataFrame) else ami_lf
    ami_monthly = (
        lf.with_columns(pl.col("timestamp").dt.strftime("%Y-%m").alias("_ym"))
        .group_by(["household_id", "_ym"])
        .agg(
            pl.col("active_kwh").fill_null(0.0).sum().alias("_ami_kwh"),
            pl.len().alias("_hours_in_month"),
        )
        .filter(pl.col("_hours_in_month") >= 480)
        .collect()
    )
    if ami_monthly.is_empty():
        return empty_res

    joined = (
        valid_bills.join(ami_monthly, on=["household_id", "_ym"], how="inner")
        .filter(pl.col("_ami_kwh") > 1.0)
        .with_columns(
            (pl.col("_billed_kwh") / pl.col("_ami_kwh")).alias("_ratio"),
            (
                ((pl.col("_billed_kwh") - pl.col("_ami_kwh")).abs() / pl.col("_ami_kwh")) * 100.0
            ).alias("_abs_diff_pct"),
        )
    )
    if joined.is_empty():
        return empty_res

    med_ratio = float(joined["_ratio"].median() or 0.0)
    p25_ratio = float(joined["_ratio"].quantile(0.25, interpolation="linear") or 0.0)
    p75_ratio = float(joined["_ratio"].quantile(0.75, interpolation="linear") or 0.0)
    mean_abs_diff = float(joined["_abs_diff_pct"].mean() or 0.0)

    return {
        "cycles_compared": int(joined.height),
        "median_ratio": round(med_ratio, 3),
        "p25_ratio": round(p25_ratio, 3),
        "p75_ratio": round(p75_ratio, 3),
        "mean_abs_diff_pct": round(mean_abs_diff, 2),
        "note": (
            f"Conciliación mensual sobre {joined.height} ciclos con >=480 h AMI: "
            f"mediana kWh facturado/AMI = {med_ratio:.3f} (desviación por fecha móvil de corte)."
        ),
    }


def _compute_temporal_alignment(
    min_ts: Any,
    max_ts: Any,
    billing_audit: dict[str, Any],
    billing_df: pl.DataFrame | None,
) -> dict[str, Any]:
    ami_start = min_ts.strftime("%Y-%m-%d") if min_ts is not None else None
    ami_end = max_ts.strftime("%Y-%m-%d") if max_ts is not None else None

    bill_start = billing_audit.get("billing_period_min")
    bill_end = billing_audit.get("billing_period_max")
    if (
        (bill_start is None or bill_end is None)
        and billing_df is not None
        and not billing_df.is_empty()
    ):
        if "billing_period" in billing_df.columns:
            periods = [str(p)[:10] for p in billing_df["billing_period"].drop_nulls().to_list()]
            if periods:
                bill_start = bill_start or min(periods)
                bill_end = bill_end or max(periods)

    overlap_days: int | None = None
    if ami_start and ami_end and bill_start and bill_end:
        from datetime import date

        try:
            s_ov = max(date.fromisoformat(ami_start[:10]), date.fromisoformat(str(bill_start)[:10]))
            e_ov = min(date.fromisoformat(ami_end[:10]), date.fromisoformat(str(bill_end)[:10]))
            overlap_days = max(0, (e_ov - s_ov).days)
        except ValueError:
            overlap_days = None

    return {
        "ami_start": ami_start,
        "ami_end": ami_end,
        "billing_start": str(bill_start)[:10] if bill_start else None,
        "billing_end": str(bill_end)[:10] if bill_end else None,
        "dias_mora_ref_date": billing_audit.get("effective_ref_date")
        or billing_audit.get("ref_date"),
        "overlap_days": overlap_days,
    }


def audit_raw_dataset(raw_dir: Any, mapping: SchemaMappingConfig) -> DataAuditReport:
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

    billing_df = bundle.billing.collect() if bundle.billing is not None else None
    billing_audit = dict(bundle.billing_status_audit or {})
    reconciliation = compute_billing_ami_reconciliation(lf, billing_df)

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
            billing_status_audit=billing_audit,
            temporal_alignment=_compute_temporal_alignment(None, None, billing_audit, billing_df),
            billing_ami_reconciliation=reconciliation,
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
        billing_status_audit=billing_audit,
        temporal_alignment=_compute_temporal_alignment(min_ts, max_ts, billing_audit, billing_df),
        billing_ami_reconciliation=reconciliation,
    )
