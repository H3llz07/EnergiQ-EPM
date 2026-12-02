"""Canonical column definitions and standardized processed artifact filenames."""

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

CANONICAL_CUSTOMER_COLS = (
    "household_id",
    "stratum",
    "municipality",
)

CANONICAL_NOTIFICATION_COLS = (
    "household_id",
    "sent_at",
    "channel",
    "message_type",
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
