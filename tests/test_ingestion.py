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


def test_load_ami_preserves_nulls_normalizes_tz_handles_thousands_and_3phase(
    tmp_path: Path,
) -> None:
    csv_path = tmp_path / "consumos_epm.csv"
    # UTC timestamps (18:00 Bogota = 23:00Z), multi-thousands, null active_kwh, vc=0 bifasic
    csv_path.write_text(
        "id_service,date,cons,reactive_in,reactive_in_ex,reactive_cap,reactive_ex,va,vb,vc,ia,ib,ic\n"
        'H15,2026-10-01T23:00:00Z,"1,234.50",0.10,0.05,0.02,0.07,120.0,122.0,0,1.5,1.5,0\n'
        "H15,2026-10-02T00:00:00-05:00,,0.10,0.00,0.02,0.02,120.0,122.0,0,1.0,1.0,0\n"
        'H15,2026-10-02 01:00:00,"1,234,567",0.10,0.00,0.02,0.02,120.0,122.0,121.0,1.0,1.0,1.0\n',
        encoding="utf-8",
    )
    mapping = TableMapping(
        file_glob="*consum*.csv",
        fallback_glob="*ami*.parquet",
        columns={
            "household_id": "id_service",
            "timestamp": "date",
            "active_kwh": "cons",
            "reactive_in": "reactive_in",
            "reactive_in_ex_kwh": "reactive_in_ex",
            "reactive_cap": "reactive_cap",
            "reactive_ex_kwh": "reactive_ex",
            "va": "va",
            "vb": "vb",
            "vc": "vc",
            "ia": "ia",
            "ib": "ib",
            "ic": "ic",
        },
    )

    loaded = load_ami_table(tmp_path, mapping)
    assert isinstance(loaded.frame, pl.LazyFrame)
    df = loaded.frame.sort("timestamp").collect()

    assert df.height == 3
    assert df["timestamp"].dtype == pl.Datetime("us")
    # 2026-10-01T23:00:00Z -> 2026-10-01 18:00:00 America/Bogota naive
    assert df["timestamp"][0].hour == 18
    assert df["active_kwh"][0] == pytest.approx(1234.50)
    assert df["active_kwh"][1] is None  # null must NOT be coerced to 0.0
    assert df["active_kwh"][2] == pytest.approx(1234567.0)
    assert loaded.audit.null_active_kwh_rows == 1
    assert "reactive_in_ex_kwh" in df.columns
    assert df["reactive_in_ex_kwh"][0] == pytest.approx(0.05)
    # vc == 0 in bifasic row must not dilute (120 + 122) / 2 = 121.0
    assert df["voltage_v"][0] == pytest.approx(121.0)
    assert df["current_a"][0] == pytest.approx(3.0)
    assert df["current_a"][2] == pytest.approx(3.0)


def test_load_epm_billing_reconstructs_pending_zero_bill_and_subsidy(tmp_path: Path) -> None:
    import json

    (tmp_path / "consumos.csv").write_text(
        "id_service,date,cons\nH15,2026-06-01 00:00:00,1.0\n", encoding="utf-8"
    )
    concepts = json.dumps(
        [
            {"concept": "Energía activa", "total": 100000.0},
            {"concept": "Energía reactiva en exceso", "total": 14278.0},
            {"concept": "Subsidios", "total": -20000.0},
            {"concept": "Ajuste subsidios", "total": 5000.0},
            {"concept": "Excedentes autogeneración Exc1", "total": -101321.0},
        ]
    )
    concepts_escaped = concepts.replace('"', '""')
    (tmp_path / "facturas.csv").write_text(
        "id_service,date,payment_value,state,concepts\n"
        f'H15,2026-06-24,0.0,Pendiente,"{concepts_escaped}"\n',
        encoding="utf-8",
    )

    from energiq.config import EnergiQConfig

    mapping = EnergiQConfig.load(Path("configs")).schema_mapping
    bundle = load_raw_tables(tmp_path, mapping)
    assert bundle.billing is not None
    billing = bundle.billing.collect()

    assert billing.height == 1
    row = billing.row(0, named=True)
    # 100000 + 14278 - 20000 = 94278 (excluding Ajuste subsidios and solar carry-forward)
    assert row["bill_amount_cop"] == pytest.approx(94278.0)
    assert row["subsidy_cop"] == pytest.approx(20000.0)
