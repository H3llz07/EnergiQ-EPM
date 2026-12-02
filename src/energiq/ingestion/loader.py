"""Adaptive lazy CSV/Parquet loaders mapped through configs/schema_mapping.yaml."""

import ast
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import polars as pl

from energiq.config import SchemaMappingConfig, TableMapping
from energiq.contracts import CANONICAL_AMI_OPTIONAL_COLS, CANONICAL_AMI_REQUIRED_COLS

OPTIONAL_FLOAT_COLS = frozenset({"bill_amount_cop", "subsidy_cop", "days_overdue"})
OPTIONAL_INT_COLS = frozenset({"stratum", "days"})
OPTIONAL_TIMESTAMP_COLS = frozenset({"sent_at"})
AMI_PHASE_HELPER_COLS = ("va", "vb", "vc", "ia", "ib", "ic", "reactive_in", "reactive_cap")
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
    billing_status_audit: dict[str, Any] = field(default_factory=dict)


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
    """Parse numeric column supporting dot/comma decimals and multi-thousands separators."""
    if dtype.is_numeric():
        return pl.col(col_name).cast(pl.Float64, strict=False)
    cleaned = pl.col(col_name).cast(pl.String).str.strip_chars().str.replace_all(r"\s+", "")
    has_dot = cleaned.str.contains(".", literal=True)
    has_comma = cleaned.str.contains(",", literal=True)
    multi_comma_thousands = cleaned.str.contains(r"^[+-]?\d{1,3}(,\d{3})+$")
    multi_dot_thousands = cleaned.str.contains(r"^[+-]?\d{1,3}(\.\d{3})+$")
    normalized = (
        pl.when(has_comma & ~has_dot)
        .then(
            pl.when(multi_comma_thousands)
            .then(cleaned.str.replace_all(",", "", literal=True))
            .otherwise(cleaned.str.replace(",", "."))
        )
        .when(has_dot & ~has_comma & multi_dot_thousands)
        .then(cleaned.str.replace_all(".", "", literal=True))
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
    if isinstance(dtype, pl.Datetime):
        if dtype.time_zone is not None:
            return (
                pl.col(col_name)
                .dt.convert_time_zone("America/Bogota")
                .dt.replace_time_zone(None)
                .cast(pl.Datetime("us"))
            )
        return pl.col(col_name).cast(pl.Datetime("us"))
    if dtype == pl.Date:
        return pl.col(col_name).cast(pl.Datetime("us"))
    text = pl.col(col_name).cast(pl.String).str.strip_chars()
    has_tz = text.str.contains(r"(Z|[+-]\d{2}:?\d{2})$")
    tz_parsed = (
        pl.when(has_tz)
        .then(text.str.to_datetime(time_zone="UTC", strict=False))
        .otherwise(None)
        .dt.convert_time_zone("America/Bogota")
        .dt.replace_time_zone(None)
        .cast(pl.Datetime("us"))
    )
    naive_text = pl.when(~has_tz).then(text).otherwise(None)
    return pl.coalesce(
        [
            tz_parsed,
            naive_text.str.to_datetime(strict=False),
            naive_text.str.to_datetime("%d/%m/%Y %H:%M:%S", strict=False),
            naive_text.str.to_datetime("%d/%m/%Y %H:%M", strict=False),
            naive_text.str.to_date("%d/%m/%Y", strict=False).cast(pl.Datetime("us")),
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
    empty_result = {
        "active_energy_cop": 0.0,
        "billed_kwh": None,
        "subsidy_cop": 0.0,
        "reactive_surcharge_cop": 0.0,
        "mora_interest_cop": 0.0,
        "active_unit_cop": None,
        "tariff_code": "RES_EPM",
    }
    if not isinstance(raw_concepts, str) or not raw_concepts.strip():
        return dict(empty_result)
    try:
        parsed = ast.literal_eval(raw_concepts)
    except (ValueError, SyntaxError):
        return dict(empty_result)
    if not isinstance(parsed, list):
        return dict(empty_result)

    seen: set[tuple[Any, ...]] = set()
    active_energy_cop = 0.0
    billed_kwh = 0.0
    subsidy_cop = 0.0
    reactive_surcharge_cop = 0.0
    mora_interest_cop = 0.0
    active_units: list[float] = []
    weighted_unit_num = 0.0
    weighted_unit_den = 0.0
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
        elif concept_low == "energía reactiva en exceso" and total > 0.0:
            reactive_surcharge_cop += total
        elif "reactiva" in concept_low and "ajuste" not in concept_low and total > 0.0:
            reactive_surcharge_cop += total
        elif "mora" in concept_low and total > 0.0:
            mora_interest_cop += total
        elif concept_low in {"energía activa", "energia activa"}:
            if total > 0.0:
                active_energy_cop += total
            qty_raw = item.get("quantity")
            qty = float(qty_raw) if qty_raw is not None else 0.0
            if qty > 0.0:
                billed_kwh += qty
            unit_v = item.get("unit_value")
            if unit_v is not None:
                unit_val = float(unit_v)
                active_units.append(unit_val)
                if qty > 0.0:
                    weighted_unit_num += unit_val * qty
                    weighted_unit_den += qty

    if weighted_unit_den > 0.0:
        active_unit_cop: float | None = weighted_unit_num / weighted_unit_den
    elif active_units:
        active_unit_cop = sum(active_units) / len(active_units)
    else:
        active_unit_cop = None

    return {
        "active_energy_cop": round(active_energy_cop, 2),
        "billed_kwh": round(billed_kwh, 3) if billed_kwh > 0.0 else None,
        "subsidy_cop": round(subsidy_cop, 2),
        "reactive_surcharge_cop": round(reactive_surcharge_cop, 2),
        "mora_interest_cop": round(mora_interest_cop, 2),
        "active_unit_cop": round(active_unit_cop, 3) if active_unit_cop is not None else None,
        "tariff_code": tariff_code,
    }


def _normalize_epm_billing_df(
    df: pl.DataFrame,
    ref_date: date | None,
    *,
    audit_out: dict[str, Any] | None = None,
) -> pl.DataFrame:
    """Normalize raw EPM facturas.csv with hybrid Cancelada rule, dedup concepts, and mora."""
    out_schema = {
        "household_id": pl.String,
        "billing_period": pl.String,
        "bill_amount_cop": pl.Float64,
        "billed_kwh": pl.Float64,
        "tariff_code": pl.String,
        "subsidy_cop": pl.Float64,
        "payment_status": pl.String,
        "days_overdue": pl.Int64,
        "is_matured": pl.Boolean,
        "reactive_surcharge_cop": pl.Float64,
        "mora_interest_cop": pl.Float64,
        "active_unit_cop": pl.Float64,
    }
    if df.is_empty():
        if audit_out is not None:
            audit_out.update(
                {
                    "raw_rows": 0,
                    "retained_rows": 0,
                    "excluded_rows": 0,
                    "pagada_rows": 0,
                    "pendiente_rows": 0,
                    "cancelada_raw_rows": 0,
                    "cancelada_unpaid_excluded": 0,
                    "cancelada_paid_with_sibling_excluded": 0,
                    "cancelada_paid_retained": 0,
                    "billing_period_min": None,
                    "billing_period_max": None,
                    "effective_ref_date": ref_date.isoformat() if ref_date else None,
                    "policy": "hybrid_cancelada_v1",
                }
            )
        return pl.DataFrame(schema=out_schema)

    raw_rows_list = list(df.iter_rows(named=True))
    non_cancelada_months: set[tuple[str, str]] = set()
    for row in raw_rows_list:
        raw_state = str(row.get("payment_status") or "").strip().lower()
        if raw_state != "cancelada":
            hh = str(row.get("household_id") or "").strip()
            ym = str(row.get("billing_period") or "").strip()[:7]
            if hh and ym:
                non_cancelada_months.add((hh, ym))

    pagada_rows = 0
    pendiente_rows = 0
    cancelada_raw_rows = 0
    cancelada_unpaid_excluded = 0
    cancelada_paid_with_sibling_excluded = 0
    cancelada_paid_retained = 0
    retained_raw_rows: list[tuple[dict[str, Any], str, date | None]] = []

    for row in raw_rows_list:
        raw_state = str(row.get("payment_status") or "").strip().lower()
        pay_date = _parse_iso_date(row.get("date_payment"))
        hh = str(row.get("household_id") or "").strip()
        ym = str(row.get("billing_period") or "").strip()[:7]

        if raw_state == "cancelada":
            cancelada_raw_rows += 1
            if pay_date is None:
                cancelada_unpaid_excluded += 1
                continue
            if (hh, ym) in non_cancelada_months:
                cancelada_paid_with_sibling_excluded += 1
                continue
            cancelada_paid_retained += 1
        elif raw_state == "pagada":
            pagada_rows += 1
        elif raw_state == "pendiente":
            pendiente_rows += 1

        retained_raw_rows.append((row, raw_state, pay_date))

    effective_ref = ref_date
    if effective_ref is None:
        valid_pays = [p for _, _, p in retained_raw_rows if p is not None]
        if valid_pays:
            effective_ref = max(valid_pays)

    records: list[dict[str, Any]] = []
    for row, raw_state, pay_date in retained_raw_rows:
        parsed = _parse_dedup_epm_concepts(row.get("concepts"))
        exp_date = _parse_iso_date(row.get("date_expiration"))
        bill_period = str(row.get("billing_period") or "").strip()[:10]
        is_matured = (
            True if (exp_date is None or effective_ref is None) else exp_date <= effective_ref
        )

        if raw_state in {"pagada", "cancelada"} and pay_date is not None and exp_date is not None:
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
        raw_bill_amount = float(row.get("bill_amount_cop") or 0.0)
        if raw_state == "pendiente" and raw_bill_amount <= 0.0:
            reconstructed = (
                parsed["active_energy_cop"]
                + parsed["reactive_surcharge_cop"]
                - parsed["subsidy_cop"]
            )
            bill_amount_cop = round(max(0.0, reconstructed), 2)
        else:
            bill_amount_cop = raw_bill_amount

        records.append(
            {
                "household_id": str(row.get("household_id") or "").strip(),
                "billing_period": bill_period,
                "bill_amount_cop": bill_amount_cop,
                "billed_kwh": parsed["billed_kwh"],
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

    periods = [str(r["billing_period"]) for r in records if r["billing_period"]]
    if audit_out is not None:
        audit_out.update(
            {
                "raw_rows": len(raw_rows_list),
                "retained_rows": len(records),
                "excluded_rows": len(raw_rows_list) - len(records),
                "pagada_rows": pagada_rows,
                "pendiente_rows": pendiente_rows,
                "cancelada_raw_rows": cancelada_raw_rows,
                "cancelada_unpaid_excluded": cancelada_unpaid_excluded,
                "cancelada_paid_with_sibling_excluded": cancelada_paid_with_sibling_excluded,
                "cancelada_paid_retained": cancelada_paid_retained,
                "billing_period_min": min(periods) if periods else None,
                "billing_period_max": max(periods) if periods else None,
                "effective_ref_date": effective_ref.isoformat() if effective_ref else None,
                "policy": "hybrid_cancelada_v1",
            }
        )

    if not records:
        return pl.DataFrame(schema=out_schema)

    return pl.DataFrame(records, schema=out_schema).sort(["household_id", "billing_period"])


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

    standardized_lf = lf.with_columns(cast_exprs)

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
    elif any(col in present_cols for col in ("va", "vb", "vc")):
        phase_v_exprs = [
            pl.when(pl.col(col) > 0.0).then(pl.col(col)).otherwise(None)
            for col in ("va", "vb", "vc")
            if col in present_cols
        ]
        derived_exprs.append(pl.mean_horizontal(phase_v_exprs).alias("voltage_v"))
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

    if "current_a" not in present_cols and any(col in present_cols for col in ("ia", "ib", "ic")):
        phase_i_exprs = [
            pl.col(col).fill_null(0.0).abs() for col in ("ia", "ib", "ic") if col in present_cols
        ]
        derived_exprs.append(pl.sum_horizontal(phase_i_exprs).alias("current_a"))
        available_optional.append("current_a")

    if derived_exprs:
        standardized_lf = standardized_lf.with_columns(derived_exprs)

    standardized_cols = set(standardized_lf.collect_schema().names())
    drop_helpers = [c for c in AMI_PHASE_HELPER_COLS if c in standardized_cols]
    if drop_helpers:
        standardized_lf = standardized_lf.drop(drop_helpers)

    available_optional = list(dict.fromkeys(available_optional))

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

    cleaned_lf = (
        standardized_lf.filter(
            pl.col("household_id").is_not_null() & pl.col("timestamp").is_not_null()
        )
        .with_columns(
            solar_export_expr.alias("solar_export_kwh"),
            pl.when(pl.col("active_kwh") < 0.0)
            .then(0.0)
            .otherwise(pl.col("active_kwh"))
            .alias("active_kwh"),
        )
        .unique(subset=["household_id", "timestamp"], keep="first", maintain_order=True)
        .sort(["household_id", "timestamp"])
    )

    # Lightweight scalar-only audit pass keeps cleaned_lf lazy without materializing full rows
    raw_audit = standardized_lf.select(
        pl.len().alias("raw_rows"),
        pl.col("active_kwh").null_count().alias("null_active_kwh_rows"),
        (pl.col("active_kwh") < 0.0).fill_null(False).sum().alias("negative_active_kwh_rows"),
        pl.struct(["household_id", "timestamp"]).n_unique().alias("unique_keys"),
    ).collect()
    raw_rows = int(raw_audit["raw_rows"][0])
    null_active_kwh_rows = int(raw_audit["null_active_kwh_rows"][0])
    negative_active_kwh_rows = int(raw_audit["negative_active_kwh_rows"][0])
    unique_keys = int(raw_audit["unique_keys"][0]) if raw_rows > 0 else 0
    duplicate_rows = max(0, raw_rows - unique_keys)
    clean_rows = int(cleaned_lf.select(pl.len()).collect().item())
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
    return LoadedAmiTable(frame=cleaned_lf, audit=audit)


def load_optional_table(
    raw_dir: Path,
    mapping: TableMapping,
    *,
    billing_ref_date: date | None = None,
    billing_audit_out: dict[str, Any] | None = None,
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
        normalized = _normalize_epm_billing_df(
            lf.collect(),
            ref_date=billing_ref_date,
            audit_out=billing_audit_out,
        )
        return normalized.lazy()
    if billing_audit_out is not None:
        df_basic = lf.collect()
        periods = (
            [str(p) for p in df_basic["billing_period"].drop_nulls().to_list()]
            if "billing_period" in df_basic.columns
            else []
        )
        billing_audit_out.update(
            {
                "raw_rows": df_basic.height,
                "retained_rows": df_basic.height,
                "excluded_rows": 0,
                "billing_period_min": min(periods) if periods else None,
                "billing_period_max": max(periods) if periods else None,
                "policy": "passthrough",
            }
        )
        return df_basic.lazy()
    return lf


def load_raw_tables(raw_dir: Path, schema_mapping: SchemaMappingConfig) -> RawTablesBundle:
    """Load required AMI table plus optional billing, customers, notifications, and open arrears."""
    ami = load_ami_table(raw_dir, schema_mapping.ami)
    open_arrears, ref_date = _load_open_arrears(raw_dir, schema_mapping)
    billing_status_audit: dict[str, Any] = {}
    billing = load_optional_table(
        raw_dir,
        schema_mapping.billing,
        billing_ref_date=ref_date,
        billing_audit_out=billing_status_audit,
    )
    customers = load_optional_table(raw_dir, schema_mapping.customers)
    notifications = load_optional_table(raw_dir, schema_mapping.notifications)
    return RawTablesBundle(
        ami=ami,
        billing=billing,
        customers=customers,
        notifications=notifications,
        open_arrears=open_arrears,
        billing_status_audit=billing_status_audit,
    )
