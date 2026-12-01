from pathlib import Path

import polars as pl
import pytest

from energiq.config import SchemaMappingConfig, TableMapping
from energiq.ingestion.loader import load_ami_table, load_raw_tables


def _default_mapping() -> SchemaMappingConfig:
    return SchemaMappingConfig(
        ami=TableMapping(
            file_glob="*ami*.csv",
            fallback_glob="*ami*.parquet",
            columns={
                "household_id": "household_id",
                "timestamp": "timestamp",
                "active_kwh": "active_kwh",
                "reactive_kwh": "reactive_kwh",
                "voltage_v": "voltage_v",
                "current_a": "current_a",
            },
        ),
        billing=TableMapping(
            file_glob="*factur*.csv",
            fallback_glob="*billing*.parquet",
            columns={
                "household_id": "household_id",
                "billing_period": "billing_period",
                "bill_amount_cop": "bill_amount_cop",
                "tariff_code": "tariff_code",
                "subsidy_cop": "subsidy_cop",
                "payment_status": "payment_status",
                "days_overdue": "days_overdue",
            },
        ),
        customers=TableMapping(
            file_glob="*client*.csv",
            fallback_glob="*customers*.parquet",
            columns={
                "household_id": "household_id",
                "stratum": "stratum",
                "municipality": "municipality",
            },
        ),
        notifications=TableMapping(
            file_glob="*notif*.csv",
            fallback_glob="*notifications*.parquet",
            columns={
                "household_id": "household_id",
                "sent_at": "sent_at",
                "channel": "channel",
                "message_type": "message_type",
            },
        ),
    )


def test_load_ami_csv_semicolon_bom_with_custom_mapping(tmp_path: Path) -> None:
    csv_path = tmp_path / "epm_ami_sample.csv"
    csv_path.write_text(
        "id_cliente;fecha_hora;energia_activa;energia_reactiva;voltaje\n"
        "HH_0001;2026-10-01 00:00:00;0.45;0.10;120.5\n"
        "HH_0001;2026-10-01 00:00:00;0.45;0.10;120.5\n"
        "HH_0001;2026-10-01 01:00:00;0.50;0.12;119.8\n",
        encoding="utf-8-sig",
    )
    mapping = TableMapping(
        file_glob="*ami*.csv",
        fallback_glob="*ami*.parquet",
        columns={
            "household_id": "id_cliente",
            "timestamp": "fecha_hora",
            "active_kwh": "energia_activa",
            "reactive_kwh": "energia_reactiva",
            "voltage_v": "voltaje",
            "current_a": "corriente",
        },
    )

    loaded = load_ami_table(tmp_path, mapping)
    df = loaded.frame.collect()

    assert df.height == 2
    assert loaded.audit.raw_rows == 3
    assert loaded.audit.duplicate_rows == 1
    assert loaded.audit.has_power_quality is True
    assert set(["household_id", "timestamp", "active_kwh", "reactive_kwh", "voltage_v"]).issubset(
        set(df.columns)
    )
    assert df["timestamp"].dtype == pl.Datetime


def test_load_ami_parquet_fallback_without_optional_columns(tmp_path: Path) -> None:
    pq_path = tmp_path / "epm_ami_2026.parquet"
    pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0001"],
            "timestamp": ["2026-10-01T00:00:00", "2026-10-01T01:00:00"],
            "active_kwh": [0.4, -0.1],
        }
    ).write_parquet(pq_path)

    loaded = load_ami_table(tmp_path, _default_mapping().ami)
    df = loaded.frame.collect()

    assert loaded.audit.has_power_quality is False
    assert loaded.audit.negative_active_kwh_rows == 1
    assert df.height == 2
    assert df["active_kwh"].min() == 0.0


def test_load_ami_missing_required_column_raises(tmp_path: Path) -> None:
    csv_path = tmp_path / "ami_broken.csv"
    csv_path.write_text("household_id,timestamp\nHH_0001,2026-10-01T00:00:00\n", encoding="utf-8")

    with pytest.raises(ValueError, match="active_kwh"):
        load_ami_table(tmp_path, _default_mapping().ami)


def test_load_raw_tables_handles_optional_missing(tmp_path: Path) -> None:
    (tmp_path / "ami.csv").write_text(
        "household_id,timestamp,active_kwh\nHH_0001,2026-10-01 00:00:00,0.5\n",
        encoding="utf-8",
    )
    (tmp_path / "facturacion.csv").write_text(
        "household_id,billing_period,bill_amount_cop,tariff_code,subsidy_cop,payment_status,days_overdue\n"
        "HH_0001,2026-10,145000,RES_E3,25000,al_dia,0\n",
        encoding="utf-8",
    )

    bundle = load_raw_tables(tmp_path, _default_mapping())

    assert bundle.ami.frame.collect().height == 1
    assert bundle.billing is not None
    assert bundle.billing.collect().height == 1
    assert bundle.customers is None
    assert bundle.notifications is None
