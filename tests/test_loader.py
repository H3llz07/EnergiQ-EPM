from pathlib import Path

import polars as pl
import pytest

from energiq.config import EnergiQConfig
from energiq.ingestion.loader import (
    _normalize_epm_billing_df,
    _parse_dedup_epm_concepts,
    load_raw_tables,
)


def test_parse_dedup_epm_concepts_extracts_billed_kwh_and_weighted_unit_cop() -> None:
    concepts = repr(
        [
            {
                "concept": "Energía activa",
                "quantity": 120.0,
                "unit_value": 800.0,
                "total": 96000.0,
                "asic_code": "148_C",
            },
            # Exact duplicate row (EPM 3x duplication) -> must be deduplicated
            {
                "concept": "Energía activa",
                "quantity": 120.0,
                "unit_value": 800.0,
                "total": 96000.0,
                "asic_code": "148_C",
            },
            {
                "concept": "Subsidios",
                "quantity": 1.0,
                "unit_value": -12000.0,
                "total": -12000.0,
                "asic_code": "148_C",
            },
        ]
    )
    parsed = _parse_dedup_epm_concepts(concepts)
    assert parsed["billed_kwh"] == pytest.approx(120.0, abs=1e-3)
    assert parsed["active_unit_cop"] == pytest.approx(800.0, abs=1e-3)
    assert parsed["subsidy_cop"] == pytest.approx(12000.0, abs=1e-3)
    assert parsed["tariff_code"] == "148_C"


def test_normalize_epm_billing_hybrid_cancelada_rule_and_post_filter_ref_date() -> None:
    concepts_100 = repr(
        [
            {
                "concept": "Energía activa",
                "quantity": 100.0,
                "unit_value": 770.0,
                "total": 77000.0,
                "asic_code": "148_C",
            }
        ]
    )
    raw_df = pl.DataFrame(
        {
            "household_id": ["H01", "H01", "H01", "H01", "H01"],
            "billing_period": [
                "2025-01-05",
                "2025-01-20",
                "2025-02-05",
                "2025-02-20",
                "2025-03-10",
            ],
            "date_expiration": [
                "2025-01-25",
                "2025-02-10",
                "2025-02-25",
                "2025-03-10",
                "2025-03-30",
            ],
            "date_payment": [
                "2025-01-24",  # Pagada in 2025-01
                None,  # Case A: Cancelada without payment + sibling -> EXCLUDE
                "2025-02-20",  # Pagada in 2025-02
                "2025-12-31",  # Case B: Cancelada WITH payment + sibling -> EXCLUDE
                "2025-04-10",  # Case C: Cancelada WITH payment + NO sibling -> RETAIN
            ],
            "payment_status": [
                "Pagada",
                "Cancelada",
                "Pagada",
                "Cancelada",
                "Cancelada",
            ],
            "bill_amount_cop": [77000.0, 99999.0, 77000.0, 88888.0, 77000.0],
            "concepts": [concepts_100] * 5,
        }
    )

    audit: dict[str, object] = {}
    norm = _normalize_epm_billing_df(raw_df, ref_date=None, audit_out=audit)

    assert norm.height == 3
    assert norm["billing_period"].to_list() == ["2025-01-05", "2025-02-05", "2025-03-10"]
    assert norm["billed_kwh"].to_list() == pytest.approx([100.0, 100.0, 100.0])

    retained_cancelada = norm.filter(pl.col("billing_period") == "2025-03-10").row(0, named=True)
    assert retained_cancelada["days_overdue"] == 11
    assert retained_cancelada["payment_status"] == "en_mora"

    assert audit["cancelada_unpaid_excluded"] == 1
    assert audit["cancelada_paid_with_sibling_excluded"] == 1
    assert audit["cancelada_paid_retained"] == 1
    assert audit["retained_rows"] == 3
    assert audit["excluded_rows"] == 2
    assert audit["effective_ref_date"] == "2025-04-10"
    assert audit["billing_period_min"] == "2025-01-05"
    assert audit["billing_period_max"] == "2025-03-10"


def test_load_raw_tables_exposes_billing_status_audit(tmp_path: Path) -> None:
    raw_dir = tmp_path / "raw_epm"
    raw_dir.mkdir()
    (raw_dir / "consumos.csv").write_text(
        "id_service,timestamp,active_kwh\n"
        "H01,2025-01-01 00:00:00,0.5\n"
        "H01,2025-01-01 01:00:00,0.6\n",
        encoding="utf-8",
    )
    concepts = repr(
        [
            {
                "concept": "Energía activa",
                "quantity": 50.0,
                "unit_value": 750.0,
                "total": 37500.0,
                "asic_code": "148_C",
            }
        ]
    ).replace('"', '""')
    (raw_dir / "facturas.csv").write_text(
        "id_service,id_account,date,date_expiration,date_payment,state,payment_value,concepts,platform_payments\n"
        f'H01,A1,2025-01-05,2025-01-25,2025-01-20,Pagada,37500,"{concepts}",App\n'
        f'H01,A1,2025-01-15,2025-01-30,,Cancelada,0,"{concepts}",App\n'
        f'H01,A1,2025-02-05,2025-02-25,2025-02-26,Cancelada,37500,"{concepts}",App\n',
        encoding="utf-8",
    )

    cfg = EnergiQConfig.load(Path("configs"))
    bundle = load_raw_tables(raw_dir, cfg.schema_mapping)
    assert bundle.billing is not None
    billing_df = bundle.billing.collect()
    assert billing_df.height == 2
    assert bundle.billing_status_audit["cancelada_unpaid_excluded"] == 1
    assert bundle.billing_status_audit["cancelada_paid_retained"] == 1
    assert bundle.billing_status_audit["retained_rows"] == 2
