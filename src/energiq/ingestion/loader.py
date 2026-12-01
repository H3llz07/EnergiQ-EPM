"""Adaptive lazy CSV/Parquet loaders mapped through configs/schema_mapping.yaml."""

from dataclasses import dataclass
from pathlib import Path

import polars as pl

from energiq.config import SchemaMappingConfig, TableMapping
from energiq.contracts import CANONICAL_AMI_OPTIONAL_COLS, CANONICAL_AMI_REQUIRED_COLS

OPTIONAL_FLOAT_COLS = frozenset({"bill_amount_cop", "subsidy_cop", "days_overdue"})
OPTIONAL_INT_COLS = frozenset({"stratum"})
OPTIONAL_TIMESTAMP_COLS = frozenset({"sent_at"})


@dataclass(frozen=True)
class AmiAuditInfo:
    source_files: tuple[str, ...]
    raw_rows: int
    clean_rows: int
    duplicate_rows: int
    null_active_kwh_rows: int
    negative_active_kwh_rows: int
    has_power_quality: bool
    available_optional_cols: tuple[str, ...]


@dataclass(frozen=True)
class LoadedAmiTable:
    frame: pl.LazyFrame
    audit: AmiAuditInfo


@dataclass(frozen=True)
class RawTablesBundle:
    ami: LoadedAmiTable
    billing: pl.LazyFrame | None
    customers: pl.LazyFrame | None
    notifications: pl.LazyFrame | None


def _discover_files(raw_dir: Path, mapping: TableMapping) -> list[Path]:
    csv_files = sorted(raw_dir.glob(mapping.file_glob))
    if csv_files:
        return csv_files
    if mapping.fallback_glob:
        return sorted(raw_dir.glob(mapping.fallback_glob))
    return []


def _detect_csv_separator(path: Path) -> str:
    with path.open("r", encoding="utf-8-sig", errors="replace") as fh:
        header = fh.readline()
    return ";" if header.count(";") > header.count(",") else ","


def _scan_single_file(path: Path) -> pl.LazyFrame:
    if path.suffix.lower() == ".parquet":
        lf = pl.scan_parquet(path)
    else:
        sep = _detect_csv_separator(path)
        lf = pl.scan_csv(
            path,
            separator=sep,
            encoding="utf8-lossy",
            infer_schema_length=1000,
            try_parse_dates=False,
        )

    schema_names = lf.collect_schema().names()
    bom_renames = {name: name.lstrip("\ufeff").strip() for name in schema_names}
    if any(old != new for old, new in bom_renames.items()):
        lf = lf.rename(bom_renames)
    return lf


def _scan_mapped_table(
    raw_dir: Path,
    mapping: TableMapping,
    required_cols: tuple[str, ...] = (),
) -> tuple[pl.LazyFrame, list[Path], set[str]] | None:
    files = _discover_files(raw_dir, mapping)
    if not files:
        return None

    frames = [_scan_single_file(path) for path in files]
    combined = pl.concat(frames, how="diagonal_relaxed") if len(frames) > 1 else frames[0]
    existing_cols = set(combined.collect_schema().names())

    rename_map: dict[str, str] = {}
    selected_canonical: list[str] = []
    for canonical, raw_spec in mapping.columns.items():
        candidates = [raw_spec] if isinstance(raw_spec, str) else list(raw_spec)
        matched_raw = next((cand for cand in candidates if cand in existing_cols), None)
        if matched_raw is not None:
            if matched_raw != canonical:
                rename_map[matched_raw] = canonical
            selected_canonical.append(canonical)
        elif canonical in existing_cols:
            selected_canonical.append(canonical)

    missing_required = [col for col in required_cols if col not in selected_canonical]
    if missing_required:
        missing_str = ", ".join(missing_required)
        raise ValueError(
            f"Missing required columns in {files[0].name}: {missing_str}. "
            "Check configs/schema_mapping.yaml."
        )

    if rename_map:
        combined = combined.rename(rename_map)

    selected_unique = list(dict.fromkeys(selected_canonical))
    combined = combined.select(selected_unique)
    return combined, files, set(selected_unique)


def _cast_float_expr(col_name: str, dtype: pl.DataType) -> pl.Expr:
    """Parse numeric column supporting both dot and comma decimal separators."""
    if dtype.is_numeric():
        return pl.col(col_name).cast(pl.Float64, strict=False)
    cleaned = pl.col(col_name).cast(pl.String).str.strip_chars().str.replace_all(r"\s+", "")
    has_dot = cleaned.str.contains(".", literal=True)
    has_comma = cleaned.str.contains(",", literal=True)
    normalized = (
        pl.when(has_comma & ~has_dot)
        .then(cleaned.str.replace(",", "."))
        .when(has_comma & has_dot)
        .then(
            pl.when(cleaned.str.find(r",[^.]*$").is_not_null())
            .then(cleaned.str.replace_all(".", "", literal=True).str.replace(",", "."))
            .otherwise(cleaned.str.replace_all(",", "", literal=True))
        )
        .otherwise(cleaned)
    )
    return normalized.cast(pl.Float64, strict=False)


def _cast_timestamp_expr(col_name: str, dtype: pl.DataType) -> pl.Expr:
    if dtype == pl.Datetime or isinstance(dtype, pl.Datetime):
        return pl.col(col_name).cast(pl.Datetime("us"))
    if dtype == pl.Date:
        return pl.col(col_name).cast(pl.Datetime("us"))
    text = pl.col(col_name).cast(pl.String).str.strip_chars()
    return pl.coalesce(
        [
            text.str.to_datetime(strict=False),
            text.str.to_datetime("%d/%m/%Y %H:%M:%S", strict=False),
            text.str.to_datetime("%d/%m/%Y %H:%M", strict=False),
            text.str.to_date("%d/%m/%Y", strict=False).cast(pl.Datetime("us")),
        ]
    )


def load_ami_table(raw_dir: Path, mapping: TableMapping) -> LoadedAmiTable:
    """Load, standardize, deduplicate, and audit raw AMI readings in a single disk pass."""
    scanned = _scan_mapped_table(raw_dir, mapping, required_cols=CANONICAL_AMI_REQUIRED_COLS)
    if scanned is None:
        raise FileNotFoundError(
            f"No AMI files matching '{mapping.file_glob}' or '{mapping.fallback_glob}' in {raw_dir}"
        )

    lf, files, present_cols = scanned
    schema = lf.collect_schema()

    cast_exprs: list[pl.Expr] = [
        pl.col("household_id").cast(pl.String).str.strip_chars().alias("household_id"),
        _cast_timestamp_expr("timestamp", schema["timestamp"]).alias("timestamp"),
        _cast_float_expr("active_kwh", schema["active_kwh"]).alias("active_kwh"),
    ]
    available_optional: list[str] = []
    for opt_col in CANONICAL_AMI_OPTIONAL_COLS:
        if opt_col in present_cols:
            cast_exprs.append(_cast_float_expr(opt_col, schema[opt_col]).alias(opt_col))
            available_optional.append(opt_col)

    # Single-pass materialization avoids re-scanning raw CSVs multiple times.
    standardized_df = lf.with_columns(cast_exprs).collect()

    raw_rows = standardized_df.height
    null_active_kwh_rows = int(standardized_df["active_kwh"].null_count())
    negative_active_kwh_rows = int((standardized_df["active_kwh"] < 0.0).fill_null(False).sum())
    unique_keys = (
        int(standardized_df.select(pl.struct(["household_id", "timestamp"]).n_unique()).item())
        if raw_rows > 0
        else 0
    )
    duplicate_rows = max(0, raw_rows - unique_keys)

    neg_export = (
        pl.when(pl.col("active_kwh") < 0.0)
        .then(-pl.col("active_kwh"))
        .otherwise(0.0)
        .fill_null(0.0)
    )
    if "export_kwh" in present_cols:
        ext_export = pl.col("export_kwh").fill_null(0.0).clip(lower_bound=0.0)
        solar_export_expr = pl.max_horizontal(neg_export, ext_export)
    else:
        solar_export_expr = neg_export

    cleaned_df = (
        standardized_df.filter(
            pl.col("household_id").is_not_null() & pl.col("timestamp").is_not_null()
        )
        .with_columns(
            solar_export_expr.alias("solar_export_kwh"),
            pl.when(pl.col("active_kwh").is_null() | (pl.col("active_kwh") < 0.0))
            .then(0.0)
            .otherwise(pl.col("active_kwh"))
            .alias("active_kwh"),
        )
        .unique(subset=["household_id", "timestamp"], keep="first", maintain_order=True)
        .sort(["household_id", "timestamp"])
    )

    clean_rows = cleaned_df.height
    has_power_quality = "reactive_kwh" in available_optional or "voltage_v" in available_optional

    audit = AmiAuditInfo(
        source_files=tuple(path.name for path in files),
        raw_rows=raw_rows,
        clean_rows=clean_rows,
        duplicate_rows=duplicate_rows,
        null_active_kwh_rows=null_active_kwh_rows,
        negative_active_kwh_rows=negative_active_kwh_rows,
        has_power_quality=has_power_quality,
        available_optional_cols=tuple(available_optional),
    )
    return LoadedAmiTable(frame=cleaned_df.lazy(), audit=audit)


def load_optional_table(raw_dir: Path, mapping: TableMapping) -> pl.LazyFrame | None:
    """Load and explicitly cast an optional non-AMI table if present."""
    scanned = _scan_mapped_table(raw_dir, mapping, required_cols=())
    if scanned is None:
        return None
    lf, _, present_cols = scanned
    schema = lf.collect_schema()
    cast_exprs: list[pl.Expr] = []
    if "household_id" in present_cols:
        cast_exprs.append(
            pl.col("household_id").cast(pl.String).str.strip_chars().alias("household_id")
        )
    for col_name in sorted(present_cols):
        if col_name in OPTIONAL_FLOAT_COLS:
            cast_exprs.append(_cast_float_expr(col_name, schema[col_name]).alias(col_name))
        elif col_name in OPTIONAL_INT_COLS:
            cast_exprs.append(
                _cast_float_expr(col_name, schema[col_name])
                .round(0)
                .cast(pl.Int32, strict=False)
                .alias(col_name)
            )
        elif col_name in OPTIONAL_TIMESTAMP_COLS:
            cast_exprs.append(_cast_timestamp_expr(col_name, schema[col_name]).alias(col_name))
    if cast_exprs:
        lf = lf.with_columns(cast_exprs)
    return lf


def load_raw_tables(raw_dir: Path, schema_mapping: SchemaMappingConfig) -> RawTablesBundle:
    """Load required AMI table plus optional billing, customers, and notifications tables."""
    ami = load_ami_table(raw_dir, schema_mapping.ami)
    billing = load_optional_table(raw_dir, schema_mapping.billing)
    customers = load_optional_table(raw_dir, schema_mapping.customers)
    notifications = load_optional_table(raw_dir, schema_mapping.notifications)
    return RawTablesBundle(
        ami=ami,
        billing=billing,
        customers=customers,
        notifications=notifications,
    )
