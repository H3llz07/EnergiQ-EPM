import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.config import settings
from apps.api.main import app


def _seed_processed_artifacts(data_dir: Path, dataset_mode: str = "synthetic_demo") -> None:
    audit_metrics = {
        "dataset_mode": dataset_mode,
        "total_households": 5,
        "sufficient_households": 4,
        "insufficient_households": 1,
        "temporal_coverage_days": 30,
        "active_subindices": ["curva_punta", "estabilidad", "carga_base", "calidad_electrica"],
        "has_power_quality": True,
        "sensitivity": [
            {
                "scheme": "Base (Experto)",
                "spearman_rho": 1.0,
                "mean_rank_shift": 0.0,
                "top_20_agreement": 1.0,
            },
            {
                "scheme": "Pesos iguales",
                "spearman_rho": 0.96,
                "mean_rank_shift": 1.2,
                "top_20_agreement": 0.9,
            },
        ],
        "silhouette_rows": [
            {
                "segment": "eficiente_estable",
                "label": "Eficiente estable",
                "count": 2,
                "silhouette": 0.62,
            },
            {
                "segment": "pico_nocturno",
                "label": "Pico nocturno marcado",
                "count": 2,
                "silhouette": 0.54,
            },
        ],
        "assumptions": ["Tarifa de referencia 890 COP/kWh", "Horas punta 18:00-20:59"],
        "generated_at": "2026-11-30T12:00:00Z",
    }
    (data_dir / "audit_metrics.json").write_text(
        json.dumps(audit_metrics),
        encoding="utf-8",
    )

    households_df = pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0002", "HH_0003", "HH_0004", "HH_0005"],
            "segment": [
                "pico_nocturno",
                "eficiente_estable",
                "eficiente_estable",
                "pico_nocturno",
                "sin_cobertura",
            ],
            "segment_label": [
                "Pico nocturno marcado",
                "Eficiente estable",
                "Eficiente estable",
                "Pico nocturno marcado",
                "Cobertura insuficiente",
            ],
            "ice_score": [42.5, 84.0, 91.5, 58.0, 0.0],
            "tariff_risk_score": [82.0, 21.0, 18.0, 55.0, 10.0],
            "tariff_risk_level": ["alto", "bajo", "bajo", "medio", "bajo"],
            "monthly_kwh": [320.0, 180.0, 160.0, 290.0, 0.0],
            "potential_saving_kwh": [45.0, 12.0, 10.0, 35.0, 0.0],
            "potential_saving_cop": [40050.0, 10680.0, 8900.0, 31150.0, 0.0],
            "coverage_status": [
                "sufficient",
                "sufficient",
                "sufficient",
                "sufficient",
                "insufficient",
            ],
        }
    )
    households_df.write_parquet(data_dir / "households_ice.parquet")


def test_health_endpoint_ok() -> None:
    client = TestClient(app)
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json()["status"] == "ok"


def test_data_status_and_portfolio_summary_propagate_dataset_mode(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_processed_artifacts(tmp_path, dataset_mode="epm_real")
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")

    client = TestClient(app)

    status_resp = client.get("/api/diagnostics/data-status")
    assert status_resp.status_code == 200
    status_data = status_resp.json()
    assert status_data["dataset_mode"] == "epm_real"
    assert status_data["total_households"] == 5
    assert status_data["sufficient_households"] == 4
    assert status_data["insufficient_households"] == 1
    assert len(status_data["sensitivity"]) == 2
    assert len(status_data["silhouette_rows"]) == 2

    summary_resp = client.get("/api/portfolio/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["dataset_mode"] == "epm_real"
    assert summary["total_households"] == 5
    assert summary["high_risk_households"] == 1
    assert summary["total_potential_saving_cop_month"] == pytest.approx(90780.0, abs=1e-2)
    assert len(summary["ice_histogram"]) == 10
    assert sum(b["count"] for b in summary["ice_histogram"]) == 5
    assert {r["risk_level"] for r in summary["tariff_risk_distribution"]} == {
        "bajo",
        "medio",
        "alto",
    }
    assert sum(r["count"] for r in summary["tariff_risk_distribution"]) == 5


def test_portfolio_households_filters_sorting_and_pagination(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_processed_artifacts(tmp_path, dataset_mode="synthetic_demo")
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)

    client = TestClient(app)

    # Filter by segment + risk + sort
    resp = client.get(
        "/api/portfolio/households",
        params={"segment": "pico_nocturno", "sort_by": "ice_score", "sort_dir": "asc"},
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["dataset_mode"] == "synthetic_demo"
    assert data["total"] == 2
    assert [item["household_id"] for item in data["items"]] == ["HH_0001", "HH_0004"]

    # Filter by min_ice/max_ice + search
    resp_range = client.get(
        "/api/portfolio/households",
        params={"min_ice": 80, "max_ice": 100, "search": "0003"},
    )
    assert resp_range.status_code == 200
    assert resp_range.json()["total"] == 1
    assert resp_range.json()["items"][0]["household_id"] == "HH_0003"

    # Pagination
    resp_page = client.get(
        "/api/portfolio/households",
        params={"sort_by": "household_id", "sort_dir": "asc", "page": 2, "page_size": 2},
    )
    assert resp_page.status_code == 200
    page_data = resp_page.json()
    assert page_data["total"] == 5
    assert page_data["page"] == 2
    assert [item["household_id"] for item in page_data["items"]] == ["HH_0003", "HH_0004"]


def test_missing_artifacts_returns_503_never_fake_fallback(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    client = TestClient(app)

    for path in (
        "/api/diagnostics/data-status",
        "/api/portfolio/summary",
        "/api/portfolio/households",
    ):
        resp = client.get(path)
        assert resp.status_code == 503
        assert "artefactos" in resp.json()["detail"].lower()
