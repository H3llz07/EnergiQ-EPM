import json
from pathlib import Path

import pytest

from energiq.audit.profiler import DataAuditReport, audit_raw_dataset
from energiq.config import EnergiQConfig
from energiq.ingestion.loader import load_raw_tables
from energiq.synthetic.generator import generate_synthetic_dataset


def test_generate_synthetic_dataset_deterministic_with_edge_cases(tmp_path: Path):
    summary = generate_synthetic_dataset(output_dir=tmp_path, n_households=120, days=60, seed=42)

    assert summary["dataset_mode"] == "synthetic_demo"
    assert summary["n_households"] == 120
    assert (tmp_path / "ami_sintetico.csv").exists()
    assert (tmp_path / "facturas_sinteticas.csv").exists()
    assert (tmp_path / "clientes_sinteticos.csv").exists()
    assert (tmp_path / "notificaciones_sinteticas.csv").exists()

    meta = json.loads((tmp_path / "synthetic_metadata.json").read_text(encoding="utf-8"))
    assert meta["dataset_mode"] == "synthetic_demo"
    assert meta["seed"] == 42
    assert meta["edge_case_households"]["under_72h"] == ["HH_0118", "HH_0119"]
    assert meta["edge_case_households"]["zero_kwh"] == ["HH_0120"]

    # Deterministic re-run produces identical AMI CSV bytes
    run2 = tmp_path / "run2"
    generate_synthetic_dataset(output_dir=run2, n_households=120, days=60, seed=42)
    ami_bytes_1 = (tmp_path / "ami_sintetico.csv").read_bytes()
    ami_bytes_2 = (run2 / "ami_sintetico.csv").read_bytes()
    assert ami_bytes_1 == ami_bytes_2


def test_audit_raw_dataset_and_loader_compatibility(tmp_path: Path):
    cfg = EnergiQConfig.load(Path("configs"))
    generate_synthetic_dataset(output_dir=tmp_path, n_households=24, days=10, seed=42)

    report = audit_raw_dataset(raw_dir=tmp_path, mapping=cfg.schema_mapping)
    assert isinstance(report, DataAuditReport)
    assert report.total_households == 24
    assert report.sufficient_households == 21
    assert report.insufficient_households == 3
    assert report.has_power_quality is True
    assert report.temporal_coverage_days == 10
    assert "ami_sintetico.csv" in report.ami_files
    assert report.missing_pct_by_col["active_kwh"] == 0.0

    bundle = load_raw_tables(tmp_path, cfg.schema_mapping)
    assert bundle.ami.audit.has_power_quality is True
    assert bundle.billing is not None
    assert bundle.customers is not None
    assert bundle.notifications is not None
    assert report.temporal_alignment["ami_start"] is not None
    assert report.temporal_alignment["billing_start"] is not None
    assert report.billing_status_audit["retained_rows"] > 0


def test_compute_billing_ami_reconciliation_measures_monthly_overlap() -> None:
    from datetime import datetime, timedelta

    import polars as pl

    from energiq.audit.profiler import compute_billing_ami_reconciliation

    base = datetime(2026, 5, 1, 0, 0, 0)
    ami_rows = [
        {
            "household_id": "H01",
            "timestamp": base + timedelta(hours=h),
            "active_kwh": 0.5,
        }
        for h in range(30 * 24)
    ]
    ami_lf = pl.DataFrame(ami_rows).lazy()
    billing_df = pl.DataFrame(
        {
            "household_id": ["H01"],
            "billing_period": ["2026-05-28"],
            "billed_kwh": [360.0],
        }
    )
    rec = compute_billing_ami_reconciliation(ami_lf, billing_df)
    assert rec["cycles_compared"] == 1
    assert rec["median_ratio"] == pytest.approx(1.0, abs=1e-3)
    assert rec["mean_abs_diff_pct"] == pytest.approx(0.0, abs=1e-2)


def test_generate_synthetic_dataset_has_non_uniform_notification_counts(tmp_path: Path) -> None:
    import polars as pl

    generate_synthetic_dataset(output_dir=tmp_path, n_households=30, days=10, seed=42)
    notif_df = pl.read_csv(tmp_path / "notificaciones_sinteticas.csv")
    counts = notif_df.group_by("household_id").len()
    assert counts["len"].n_unique() > 1
