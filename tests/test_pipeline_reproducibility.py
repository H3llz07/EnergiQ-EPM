from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.config import settings
from apps.api.main import app
from energiq.contracts import ARTIFACT_FILES, OUTPUT_FILES
from energiq.pipeline import PipelineSummary, run_full_pipeline
from energiq.synthetic.generator import generate_synthetic_dataset


def test_full_pipeline_reproducible_and_drives_all_api_endpoints(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    raw_dir = tmp_path / "raw"
    generate_synthetic_dataset(output_dir=raw_dir, n_households=24, days=10, seed=42)

    proc1 = tmp_path / "proc1"
    out1 = tmp_path / "out1"
    proc2 = tmp_path / "proc2"
    out2 = tmp_path / "out2"

    summary1 = run_full_pipeline(
        raw_dir=raw_dir,
        config_dir=Path("configs"),
        processed_dir=proc1,
        outputs_dir=out1,
        dataset_mode="synthetic_demo",
    )
    summary2 = run_full_pipeline(
        raw_dir=raw_dir,
        config_dir=Path("configs"),
        processed_dir=proc2,
        outputs_dir=out2,
        dataset_mode="synthetic_demo",
    )

    assert isinstance(summary1, PipelineSummary)
    assert summary1.recommendations_count == summary2.recommendations_count
    assert summary1.total_households == 24
    assert summary1.sufficient_households == 21
    assert summary1.insufficient_households == 3

    for filename in ARTIFACT_FILES.values():
        assert (proc1 / filename).exists()
    for filename in OUTPUT_FILES.values():
        assert (out1 / filename).exists()

    # Exact reproducibility across independent runs
    assert (out1 / OUTPUT_FILES["ice_table"]).read_bytes() == (
        out2 / OUTPUT_FILES["ice_table"]
    ).read_bytes()
    assert pl.read_parquet(proc1 / ARTIFACT_FILES["households_ice"]).equals(
        pl.read_parquet(proc2 / ARTIFACT_FILES["households_ice"])
    )
    hh_df = pl.read_parquet(proc1 / ARTIFACT_FILES["households_ice"])
    assert "subsidy_share" in hh_df.columns
    import json

    pm_artifact = json.loads((proc1 / ARTIFACT_FILES["payment_model"]).read_text(encoding="utf-8"))
    assert "model_benchmark" in pm_artifact
    assert "model_family" in pm_artifact

    # Full API E2E check over pipeline-generated artifacts
    monkeypatch.setattr(settings, "DATA_PATH", proc1)
    monkeypatch.setattr(settings, "OUTPUTS_PATH", out1)
    client = TestClient(app)

    assert client.get("/health").status_code == 200

    diag = client.get("/api/diagnostics/data-status")
    assert diag.status_code == 200
    diag_payload = diag.json()
    assert diag_payload["dataset_mode"] == "synthetic_demo"
    assert len(diag_payload["correlations"]) >= 6
    assert len(diag_payload["key_findings"]) >= 2
    for corr in diag_payload["correlations"]:
        assert -1.0 <= corr["coefficient"] <= 1.0
        assert corr["headline"].strip() != ""
        assert corr["interpretation"].strip() != ""

    portfolio = client.get("/api/portfolio/summary")
    assert portfolio.status_code == 200
    assert portfolio.json()["total_households"] == 24

    listing = client.get("/api/portfolio/households?page=1&page_size=10")
    assert listing.status_code == 200
    assert listing.json()["total"] == 24

    el_nino = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert el_nino.status_code == 200
    assert el_nino.json()["sample_avoided_peak_mw"] > 0.0

    hh = client.get("/api/households/HH_0001")
    assert hh.status_code == 200
    assert hh.json()["dataset_mode"] == "synthetic_demo"

    hh_sim = client.post(
        "/api/households/HH_0001/simulate",
        json={"selected_offer_ids": [r["offer_id"] for r in hh.json()["recommendations"][:1]]},
    )
    assert hh_sim.status_code == 200

    hh_exp = client.post(
        "/api/households/HH_0001/explain",
        json={"question_key": "why_ice"},
    )
    assert hh_exp.status_code == 200

    assert client.get("/api/exports/ice-table.csv").status_code == 200
    assert client.get("/api/exports/el-nino.csv").status_code == 200
