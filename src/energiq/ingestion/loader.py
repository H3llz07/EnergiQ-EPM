"""Adaptive lazy CSV/Parquet loaders mapped through configs/schema_mapping.yaml."""

import ast
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from energiq.config import SchemaMappingConfig, TableMapping
from energiq.contracts import CANONICAL_AMI_OPTIONAL_COLS, CANONICAL_AMI_REQUIRED_COLS

OPTIONAL_FLOAT_COLS = frozenset({"bill_amount_cop", "subsidy_cop", "days_overdue"})
OPTIONAL_INT_COLS = frozenset({"stratum", "days"})
OPTIONAL_TIMESTAMP_COLS = frozenset({"sent_at"})
AMI_PHASE_HELPER_COLS = ("va", "vb", "ia", "ib", "reactive_in", "reactive_cap")
EPM_MORA_DAYS_THRESHOLD = 5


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
    open_arrears: pl.LazyFrame | None = None


def _discover_files(raw_dir: Path, mapping: TableMapping) -> list[Path]:
    csv_files = sorted(raw_dir.glob(mapping.file_glob))
    if csv_files:
        return csv_files
    if mapping.fallback_glob:
        fallbacks = (
            [mapping.fallback_glob]
            if isinstance(mapping.fallback_glob, str)
            else list(mapping.fallback_glob)
        )
        for pattern in fallbacks:
            matched = sorted(raw_dir.glob(pattern))
            if matched:
                return matched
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


def _parse_iso_date(val: Any) -> date | None:
    if val is None:
        return None
    if isinstance(val, date):
        return val
    text = str(val).strip()
    if not text:
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return None


def _parse_dedup_epm_concepts(raw_concepts: Any) -> dict[str, Any]:
    """Parse EPM serialized concepts list, deduplicating identical repeated entries."""
    if not isinstance(raw_concepts, str) or not raw_concepts.strip():
        return {
            "subsidy_cop": 0.0,
            "reactive_surcharge_cop": 0.0,
            "mora_interest_cop": 0.0,
            "active_unit_cop": None,
            "tariff_code": "RES_EPM",
        }
    try:
        parsed = ast.literal_eval(raw_concepts)
    except (ValueError, SyntaxError):
        return {
            "subsidy_cop": 0.0,
            "reactive_surcharge_cop": 0.0,
            "mora_interest_cop": 0.0,
            "active_unit_cop": None,
            "tariff_code": "RES_EPM",
        }
    if not isinstance(parsed, list):
        return {
            "subsidy_cop": 0.0,
            "reactive_surcharge_cop": 0.0,
            "mora_interest_cop": 0.0,
            "active_unit_cop": None,
            "tariff_code": "RES_EPM",
        }

    seen: set[tuple[Any, ...]] = set()
    subsidy_cop = 0.0
    reactive_surcharge_cop = 0.0
    mora_interest_cop = 0.0
    active_units: list[float] = []
    tariff_code = "RES_EPM"

    for item in parsed:
        if not isinstance(item, dict):
            continue
        key = (
            item.get("concept"),
            item.get("quantity"),
            item.get("unit_value"),
            item.get("total"),
            item.get("asic_code"),
        )
        if key in seen:
            continue
        seen.add(key)

        concept = str(item.get("concept") or "").strip()
        concept_low = concept.lower()
        total = float(item.get("total") or 0.0)
        asic = str(item.get("asic_code") or "").strip()
        if asic and tariff_code == "RES_EPM":
            tariff_code = asic

        if concept_low == "subsidios" and total < 0.0:
            subsidy_cop += abs(total)
        elif "reactiva" in concept_low and total > 0.0:
            reactive_surcharge_cop += total
        elif "mora" in concept_low and total > 0.0:
            mora_interest_cop += total
        elif concept_low == "energía activa" or concept_low == "energia activa":
            unit_v = item.get("unit_value")
            if unit_v is not None:
                active_units.append(float(unit_v))

    active_unit_cop = sum(active_units) / len(active_units) if active_units else None
    return {
        "subsidy_cop": round(subsidy_cop, 2),
        "reactive_surcharge_cop": round(reactive_surcharge_cop, 2),
        "mora_interest_cop": round(mora_interest_cop, 2),
        "active_unit_cop": round(active_unit_cop, 3) if active_unit_cop is not None else None,
        "tariff_code": tariff_code,
    }


def _normalize_epm_billing_df(df: pl.DataFrame, ref_date: date | None) -> pl.DataFrame:
    """Normalize raw EPM facturas.csv (exclude Cancelada, dedup concepts, compute maturity/mora)."""
    if df.is_empty():
        return pl.DataFrame(
            schema={
                "household_id": pl.String,
                "billing_period": pl.String,
                "bill_amount_cop": pl.Float64,
                "tariff_code": pl.String,
                "subsidy_cop": pl.Float64,
                "payment_status": pl.String,
                "days_overdue": pl.Int64,
                "is_matured": pl.Boolean,
                "reactive_surcharge_cop": pl.Float64,
                "mora_interest_cop": pl.Float64,
                "active_unit_cop": pl.Float64,
            }
        )

    effective_ref = ref_date
    if effective_ref is None and "date_payment" in df.columns:
        parsed_pays = [_parse_iso_date(v) for v in df["date_payment"].to_list()]
        valid_pays = [d for d in parsed_pays if d is not None]
        if valid_pays:
            effective_ref = max(valid_pays)

    records: list[dict[str, Any]] = []
    for row in df.iter_rows(named=True):
        raw_state = str(row.get("payment_status") or "").strip().lower()
        if raw_state == "cancelada":
            continue

        parsed = _parse_dedup_epm_concepts(row.get("concepts"))
        exp_date = _parse_iso_date(row.get("date_expiration"))
        pay_date = _parse_iso_date(row.get("date_payment"))
        bill_period = str(row.get("billing_period") or "").strip()[:10]
        is_matured = (
            True if (exp_date is None or effective_ref is None) else exp_date <= effective_ref
        )

        if raw_state == "pagada" and pay_date is not None and exp_date is not None:
            days_overdue = max(0, (pay_date - exp_date).days)
        elif (
            raw_state == "pendiente"
            and is_matured
            and exp_date is not None
            and effective_ref is not None
        ):
            days_overdue = max(0, (effective_ref - exp_date).days)
        else:
            days_overdue = 0

        norm_status = "en_mora" if days_overdue > EPM_MORA_DAYS_THRESHOLD else "al_dia"
        records.append(
            {
                "household_id": str(row.get("household_id") or "").strip(),
                "billing_period": bill_period,
                "bill_amount_cop": float(row.get("bill_amount_cop") or 0.0),
                "tariff_code": parsed["tariff_code"],
                "subsidy_cop": parsed["subsidy_cop"],
                "payment_status": norm_status,
                "days_overdue": int(days_overdue),
                "is_matured": bool(is_matured),
                "reactive_surcharge_cop": parsed["reactive_surcharge_cop"],
                "mora_interest_cop": parsed["mora_interest_cop"],
                "active_unit_cop": parsed["active_unit_cop"],
            }
        )

    if not records:
        return _normalize_epm_billing_df(df.head(0), ref_date=ref_date)

    return pl.DataFrame(
        records,
        schema={
            "household_id": pl.String,
            "billing_period": pl.String,
            "bill_amount_cop": pl.Float64,
            "tariff_code": pl.String,
            "subsidy_cop": pl.Float64,
            "payment_status": pl.String,
            "days_overdue": pl.Int64,
            "is_matured": pl.Boolean,
            "reactive_surcharge_cop": pl.Float64,
            "mora_interest_cop": pl.Float64,
            "active_unit_cop": pl.Float64,
        },
    ).sort(["household_id", "billing_period"])


def _load_open_arrears(
    raw_dir: Path,
    schema_mapping: SchemaMappingConfig,
) -> tuple[pl.LazyFrame | None, date | None]:
    """Load and join dias_mora.csv + fecha_pago.csv to compute active arrears and snapshot date."""
    if schema_mapping.delinquency is None or schema_mapping.payment_links is None:
        return None, None

    delinq_scanned = _scan_mapped_table(raw_dir, schema_mapping.delinquency, required_cols=())
    links_scanned = _scan_mapped_table(raw_dir, schema_mapping.payment_links, required_cols=())
    if delinq_scanned is None or links_scanned is None:
        return None, None

    delinq_lf, _, d_cols = delinq_scanned
    links_lf, _, l_cols = links_scanned
    if not {"bill_id", "days"}.issubset(d_cols) or not {"bill_id", "household_id"}.issubset(l_cols):
        return None, None

    d_schema = delinq_lf.collect_schema()
    d_df = delinq_lf.with_columns(
        pl.col("bill_id").cast(pl.String).str.strip_chars().alias("bill_id"),
        _cast_float_expr("days", d_schema["days"])
        .round(0)
        .cast(pl.Int64, strict=False)
        .alias("days"),
    ).collect()

    l_df = links_lf.with_columns(
        pl.col("bill_id").cast(pl.String).str.strip_chars().alias("bill_id"),
        pl.col("household_id").cast(pl.String).str.strip_chars().alias("household_id"),
    ).collect()

    ref_date: date | None = None
    if "due_date" in d_df.columns and not d_df.is_empty():
        ref_candidates: list[date] = []
        for row in d_df.select(["due_date", "days"]).iter_rows(named=True):
            due_d = _parse_iso_date(row["due_date"])
            days_v = row["days"]
            if due_d is not None and days_v is not None:
                ref_candidates.append(due_d + timedelta(days=int(days_v)))
        if ref_candidates:
            ref_date = max(ref_candidates)

    joined = (
        d_df.join(l_df, on="bill_id", how="inner")
        .filter(pl.col("household_id").is_not_null() & (pl.col("days").fill_null(0) > 0))
        .group_by("household_id")
        .agg(
            pl.len().cast(pl.Int64).alias("open_arrears_count"),
            pl.col("days").max().cast(pl.Int64).alias("open_arrears_max_days"),
        )
        .sort("household_id")
    )
    return joined.lazy(), ref_date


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
    for helper_col in AMI_PHASE_HELPER_COLS:
        if helper_col in present_cols:
            cast_exprs.append(_cast_float_expr(helper_col, schema[helper_col]).alias(helper_col))

    # Single-pass materialization avoids re-scanning raw CSVs multiple times.
    standardized_df = lf.with_columns(cast_exprs).collect()

    # Derive canonical electrical columns from multi-phase EPM telemetry when raw cols exist
    derived_exprs: list[pl.Expr] = []
    if "voltage_v" in present_cols:
        # Treat <=0V readings (blackouts / telemetry drops) as null to avoid false deviation spikes
        derived_exprs.append(
            pl.when(pl.col("voltage_v") > 0.0)
            .then(pl.col("voltage_v"))
            .otherwise(None)
            .alias("voltage_v")
        )
    elif "va" in present_cols or "vb" in present_cols:
        va_pos = (
            pl.when(pl.col("va") > 0.0).then(pl.col("va")).otherwise(None)
            if "va" in present_cols
            else pl.lit(None, dtype=pl.Float64)
        )
        vb_pos = (
            pl.when(pl.col("vb") > 0.0).then(pl.col("vb")).otherwise(None)
            if "vb" in present_cols
            else pl.lit(None, dtype=pl.Float64)
        )
        derived_exprs.append(
            pl.when(va_pos.is_not_null() & vb_pos.is_not_null())
            .then((va_pos + vb_pos) * 0.5)
            .otherwise(pl.coalesce([va_pos, vb_pos]))
            .alias("voltage_v")
        )
        available_optional.append("voltage_v")

    if "reactive_kwh" not in present_cols and (
        "reactive_in" in present_cols or "reactive_cap" in present_cols
    ):
        r_in = (
            pl.col("reactive_in").fill_null(0.0).abs()
            if "reactive_in" in present_cols
            else pl.lit(0.0)
        )
        r_cap = (
            pl.col("reactive_cap").fill_null(0.0).abs()
            if "reactive_cap" in present_cols
            else pl.lit(0.0)
        )
        derived_exprs.append((r_in + r_cap).alias("reactive_kwh"))
        available_optional.append("reactive_kwh")

    if "current_a" not in present_cols and ("ia" in present_cols or "ib" in present_cols):
        ia_expr = pl.col("ia").fill_null(0.0).abs() if "ia" in present_cols else pl.lit(0.0)
        ib_expr = pl.col("ib").fill_null(0.0).abs() if "ib" in present_cols else pl.lit(0.0)
        derived_exprs.append((ia_expr + ib_expr).alias("current_a"))
        available_optional.append("current_a")

    if derived_exprs:
        standardized_df = standardized_df.with_columns(derived_exprs)

    drop_helpers = [c for c in AMI_PHASE_HELPER_COLS if c in standardized_df.columns]
    if drop_helpers:
        standardized_df = standardized_df.drop(drop_helpers)

    available_optional = list(dict.fromkeys(available_optional))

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


def load_optional_table(
    raw_dir: Path,
    mapping: TableMapping,
    *,
    billing_ref_date: date | None = None,
) -> pl.LazyFrame | None:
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

    # Raw EPM facturas.csv carries serialized 'concepts' + 'date_expiration' + 'payment_status'
    if "concepts" in present_cols:
        normalized = _normalize_epm_billing_df(lf.collect(), ref_date=billing_ref_date)
        return normalized.lazy()
    return lf


def load_raw_tables(raw_dir: Path, schema_mapping: SchemaMappingConfig) -> RawTablesBundle:
    """Load required AMI table plus optional billing, customers, notifications, and open arrears."""
    ami = load_ami_table(raw_dir, schema_mapping.ami)
    open_arrears, ref_date = _load_open_arrears(raw_dir, schema_mapping)
    billing = load_optional_table(raw_dir, schema_mapping.billing, billing_ref_date=ref_date)
    customers = load_optional_table(raw_dir, schema_mapping.customers)
    notifications = load_optional_table(raw_dir, schema_mapping.notifications)
    return RawTablesBundle(
        ami=ami,
        billing=billing,
        customers=customers,
        notifications=notifications,
        open_arrears=open_arrears,
    )
