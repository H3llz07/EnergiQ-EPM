"""Canonical column definitions, processed artifact filenames, and shared CSV sanitization."""

import csv
import io
import re
from typing import Any

CANONICAL_AMI_COLS = (
    "household_id",
    "timestamp",
    "active_kwh",
    "export_kwh",
    "reactive_kwh",
    "reactive_ex_kwh",
    "voltage_v",
    "current_a",
)

CANONICAL_AMI_REQUIRED_COLS = (
    "household_id",
    "timestamp",
    "active_kwh",
)

CANONICAL_AMI_OPTIONAL_COLS = (
    "export_kwh",
    "reactive_kwh",
    "reactive_ex_kwh",
    "reactive_in_ex_kwh",
    "voltage_v",
    "current_a",
)

CANONICAL_BILLING_COLS = (
    "household_id",
    "billing_period",
    "bill_amount_cop",
    "tariff_code",
    "subsidy_cop",
    "payment_status",
    "days_overdue",
)

ARTIFACT_FILES = {
    "households_ice": "households_ice.parquet",
    "hourly_profiles": "hourly_profiles.parquet",
    "anomaly_events": "anomaly_events.parquet",
    "recommendations": "recommendations.parquet",
    "payment_model": "payment_model.json",
    "audit_metrics": "audit_metrics.json",
}

OUTPUT_FILES = {
    "ice_table": "tabla_ice_hogares.csv",
    "el_nino_scenarios": "escenarios_el_nino.csv",
    "portfolio": "portafolio.csv",
}

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_PURE_NUMBER_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")


def sanitize_csv_cell(value: Any) -> Any:
    """Neutralize CSV formula injection (including leading whitespace) while preserving numbers."""
    if not isinstance(value, str) or not value:
        return value
    stripped = value.lstrip(" ")
    if not stripped:
        return value
    if (value[0] in _FORMULA_PREFIXES or stripped[0] in _FORMULA_PREFIXES) and not (
        _PURE_NUMBER_RE.match(value.strip())
    ):
        return f"'{value}"
    return value


def sanitize_csv_text(csv_text: str) -> str:
    """Apply formula-injection sanitization across every cell of serialized CSV text."""
    clean = csv_text.lstrip("\ufeff")
    if not clean:
        return ""
    reader = csv.reader(io.StringIO(clean))
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for row in reader:
        writer.writerow([sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()
