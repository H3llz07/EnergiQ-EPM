import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.bootstrap import bootstrap_epm_artifacts, extract_artifacts_bundle
from apps.api.config import ApiSettings, settings
from apps.api.main import app, create_app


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
    assert sum(r["count"] for r in summary["tariff_risk_distribution"]) == 4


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


def test_store_o1_cache_defensive_copies_and_mtime_invalidation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.api.store import ArtifactStore

    _seed_processed_artifacts(tmp_path, dataset_mode="synthetic_demo")
    pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0001"],
            "hour": [0, 1],
            "household_kwh": [0.4, 0.5],
            "normalized_share": [0.44, 0.56],
            "segment_avg_kwh": [0.45, 0.50],
            "is_anomaly": [False, True],
        }
    ).write_parquet(tmp_path / "hourly_profiles.parquet")
    pl.DataFrame(
        {
            "household_id": ["HH_0001"],
            "timestamp": ["2026-10-01T01:00:00"],
            "hour": [1],
            "observed_kwh": [1.5],
            "expected_kwh": [0.5],
            "z_score": [5.2],
            "reason": ["Pico anómalo"],
        }
    ).write_parquet(tmp_path / "anomaly_events.parquet")
    pl.DataFrame(
        {
            "household_id": ["HH_0001"],
            "offer_id": ["OFF_1"],
            "title": ["Mover pico"],
            "category": ["habito"],
            "description": ["Mover lavado"],
            "estimated_saving_kwh": [10.0],
            "estimated_saving_cop": [7700.0],
            "estimated_cost_cop": [0],
            "payback_months": [0.0],
            "is_official_epm": [True],
        }
    ).write_parquet(tmp_path / "recommendations.parquet")

    store = ArtifactStore(tmp_path)

    # First hit warms O(1) indexes; second hit must NOT scan or read parquet from disk
    assert store.load_household_row("HH_0001") is not None
    assert store.load_household_profile("HH_0001").height == 2
    assert len(store.load_household_anomalies("HH_0001")) == 1
    assert len(store.load_household_recommendations("HH_0001")) == 1

    def _forbid_io(*_args: object, **_kwargs: object) -> object:
        raise AssertionError("Unexpected disk parquet read on cached O(1) lookup")

    monkeypatch.setattr(pl, "read_parquet", _forbid_io)
    monkeypatch.setattr(pl, "scan_parquet", _forbid_io)

    row_copy = store.load_household_row("HH_0001")
    assert row_copy is not None
    row_copy["ice_score"] = -999.0
    assert store.load_household_row("HH_0001")["ice_score"] == pytest.approx(42.5)  # type: ignore[index]
    assert store.load_household_profile("HH_0001").height == 2
    assert len(store.load_household_anomalies("HH_0001")) == 1
    assert len(store.load_household_recommendations("HH_0001")) == 1

    # Defensive copy on JSON audit_metrics
    m1 = store.load_audit_metrics()
    m1["dataset_mode"] = "corrupted"
    assert store.load_audit_metrics()["dataset_mode"] == "synthetic_demo"


def test_privacy_mode_error_value_error_and_health_and_default_household(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.api.store import PrivacyModeError

    assert issubclass(PrivacyModeError, PermissionError)
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    client = TestClient(app)

    # Empty data dir -> /health still 200 ok with artifacts_ready=False
    h_empty = client.get("/health")
    assert h_empty.status_code == 200
    assert h_empty.json()["status"] == "ok"
    assert h_empty.json()["artifacts_ready"] is False

    # Seed epm_real while server locked to synthetic_demo -> PrivacyModeError 403
    _seed_processed_artifacts(tmp_path, dataset_mode="epm_real")
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
    h_ready = client.get("/health")
    assert h_ready.status_code == 200
    assert h_ready.json()["artifacts_ready"] is True

    resp_403 = client.get("/api/diagnostics/data-status")
    assert resp_403.status_code == 403

    # Allowed mode -> default_household_id resolved dynamically (not hardcoded)
    monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")
    resp_ok = client.get("/api/diagnostics/data-status")
    assert resp_ok.status_code == 200
    assert resp_ok.json()["default_household_id"] == "HH_0001"

    # ValueError handler must not leak internal server paths
    (tmp_path / "audit_metrics.json").write_text('["not-an-object"]', encoding="utf-8")
    resp_val = client.get("/api/diagnostics/data-status")
    assert resp_val.status_code == 500
    assert str(tmp_path) not in resp_val.json()["detail"]


def test_portfolio_null_guards_and_search_max_length(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_processed_artifacts(tmp_path, dataset_mode="synthetic_demo")
    pl.DataFrame(
        {
            "household_id": ["H_NULL", "H_OK"],
            "segment": [None, "eficiente_estable"],
            "segment_label": [None, "Eficiente estable"],
            "ice_score": [None, 80.0],
            "tariff_risk_score": [None, 20.0],
            "tariff_risk_level": [None, "bajo"],
            "monthly_kwh": [None, 200.0],
            "potential_saving_kwh": [None, 15.0],
            "potential_saving_cop": [None, 11550.0],
            "coverage_status": ["insufficient", "sufficient"],
        }
    ).write_parquet(tmp_path / "households_ice.parquet")

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
    client = TestClient(app)

    # Default household must prefer sufficient ("H_OK" over "H_NULL")
    status = client.get("/api/diagnostics/data-status").json()
    assert status["default_household_id"] == "H_OK"

    resp = client.get("/api/portfolio/households")
    assert resp.status_code == 200
    by_id = {item["household_id"]: item for item in resp.json()["items"]}
    assert by_id["H_NULL"]["ice_score"] is None
    assert by_id["H_NULL"]["tariff_risk_score"] == 0.0
    assert by_id["H_NULL"]["tariff_risk_level"] == "bajo"

    # Search > 120 chars must be rejected with 422
    too_long = client.get("/api/portfolio/households", params={"search": "a" * 121})
    assert too_long.status_code == 422


def test_block_a_exposes_audit_creg_segment_savings_and_pillar_matrix(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_processed_artifacts(tmp_path, dataset_mode="epm_real")
    audit_path = tmp_path / "audit_metrics.json"
    audit = json.loads(audit_path.read_text(encoding="utf-8"))
    audit.update(
        {
            "has_notifications": False,
            "active_k": 3,
            "billing_status_audit": {
                "policy": "hybrid_cancelada_v1",
                "raw_rows": 345,
                "retained_rows": 321,
                "excluded_rows": 24,
                "pagada_rows": 268,
                "pendiente_rows": 50,
                "cancelada_raw_rows": 27,
                "cancelada_unpaid_excluded": 22,
                "cancelada_paid_with_sibling_excluded": 2,
                "cancelada_paid_retained": 3,
                "billing_period_min": "2025-05-13",
                "billing_period_max": "2026-09-11",
                "effective_ref_date": "2026-09-14",
            },
            "billing_ami_reconciliation": {
                "cycles_compared": 300,
                "median_ratio": 1.02,
                "p25_ratio": 0.95,
                "p75_ratio": 1.08,
                "mean_abs_diff_pct": 6.4,
                "note": "Conciliación mediana kWh facturados vs AMI dentro de tolerancia.",
            },
            "pillar_impact_matrix": [
                {
                    "pillar": f"Pilar {i}",
                    "finding": f"Hallazgo {i}",
                    "decision": f"Decisión {i}",
                    "energy_impact": f"{i * 10} kWh/mes",
                    "money_impact_cop": f"$ {i * 7700:,} COP/mes",
                }
                for i in range(1, 6)
            ],
            "external_references": [
                {
                    "decision_area": "Meta individual El Niño",
                    "entity": "CREG",
                    "document": "Resolución CREG 101 120 de 2026",
                    "source_domain": "creg.gov.co",
                    "year": "2026",
                    "consulted_at": "2026-12-02",
                    "justification": "Define bandas <90%, 90-110% y >110%.",
                }
            ],
        }
    )
    audit_path.write_text(json.dumps(audit), encoding="utf-8")

    hh_df = pl.read_parquet(tmp_path / "households_ice.parquet").with_columns(
        pl.Series(
            "creg_band",
            [
                "recargo_gt_110",
                "neutral_90_110",
                "credito_lt_90",
                "recargo_gt_110",
                "neutral_90_110",
            ],
        ),
        pl.Series("creg_excess_kwh_month", [24.0, 0.0, 0.0, 12.5, 0.0]),
    )
    hh_df.write_parquet(tmp_path / "households_ice.parquet")

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")
    client = TestClient(app)

    status_resp = client.get("/api/diagnostics/data-status")
    assert status_resp.status_code == 200
    st = status_resp.json()
    assert st["has_notifications"] is False
    assert st["active_k"] == 3
    assert st["billing_status_audit"]["cancelada_unpaid_excluded"] == 22
    assert st["billing_ami_reconciliation"]["cycles_compared"] == 300
    assert len(st["pillar_impact_matrix"]) == 5
    assert len(st["external_references"]) == 1

    summary_resp = client.get("/api/portfolio/summary")
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["creg_surcharge_risk_households"] == 2
    assert len(summary["pillar_impact_matrix"]) == 5

    by_seg = {s["segment"]: s for s in summary["segments"]}
    assert by_seg["pico_nocturno"]["potential_saving_kwh_month"] == pytest.approx(80.0, abs=1e-2)
    assert by_seg["pico_nocturno"]["potential_saving_cop_month"] == pytest.approx(71200.0, abs=1e-2)
    assert by_seg["eficiente_estable"]["potential_saving_kwh_month"] == pytest.approx(
        22.0, abs=1e-2
    )
    assert by_seg["eficiente_estable"]["potential_saving_cop_month"] == pytest.approx(
        19580.0, abs=1e-2
    )


def test_cors_allows_matching_origin_regex_and_blocks_unmatched() -> None:
    custom_app = create_app(
        ApiSettings(
            ALLOWED_ORIGINS=["http://localhost:5173"],
            ALLOWED_ORIGIN_REGEX=r"^https://energiq[a-z0-9-]*\.vercel\.app$",
        )
    )
    client = TestClient(custom_app)

    for origin in ("https://energiq-epm.vercel.app", "https://energiq-pr-49.vercel.app"):
        preflight = client.options(
            "/health",
            headers={
                "Origin": origin,
                "Access-Control-Request-Method": "GET",
            },
        )
        assert preflight.status_code == 200
        assert preflight.headers.get("access-control-allow-origin") == origin

        resp = client.get("/health", headers={"Origin": origin})
        assert resp.status_code == 200
        assert resp.headers.get("access-control-allow-origin") == origin

    blocked = client.get("/health", headers={"Origin": "https://otro-sitio.vercel.app"})
    assert blocked.status_code == 200
    assert "access-control-allow-origin" not in blocked.headers


def test_blank_origin_regex_normalizes_to_none() -> None:
    blank_settings = ApiSettings(
        ALLOWED_ORIGINS=["http://localhost:5173"],
        ALLOWED_ORIGIN_REGEX="   ",
    )
    assert blank_settings.ALLOWED_ORIGIN_REGEX is None

    empty_settings = ApiSettings(
        ALLOWED_ORIGINS=["http://localhost:5173"],
        ALLOWED_ORIGIN_REGEX="",
    )
    assert empty_settings.ALLOWED_ORIGIN_REGEX is None

    client = TestClient(create_app(empty_settings))
    resp = client.get("/health", headers={"Origin": "https://random-site.example"})
    assert resp.status_code == 200
    assert "access-control-allow-origin" not in resp.headers


def test_bootstrap_epm_artifacts_extracts_secret_bundle_and_rejects_traversal(
    tmp_path: Path,
) -> None:
    import base64
    import io
    import tarfile

    source_dir = tmp_path / "src_processed"
    source_dir.mkdir()
    _seed_processed_artifacts(source_dir, dataset_mode="epm_real")
    pl.DataFrame({"household_id": ["HH_0001"], "hour": [0], "household_kwh": [0.5]}).write_parquet(
        source_dir / "hourly_profiles.parquet"
    )
    pl.DataFrame({"household_id": ["HH_0001"], "timestamp": ["2026-01-01T00:00:00"]}).write_parquet(
        source_dir / "anomaly_events.parquet"
    )
    pl.DataFrame({"household_id": ["HH_0001"], "offer_id": ["prepago"]}).write_parquet(
        source_dir / "recommendations.parquet"
    )
    (source_dir / "payment_model.json").write_text(
        '{"supervised_model_used": true}',
        encoding="utf-8",
    )

    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as tf:
        for f in sorted(source_dir.iterdir()):
            tf.add(f, arcname=f.name)
    secret_file = tmp_path / "epm_artifacts.tar.gz.b64"
    secret_file.write_text(
        base64.b64encode(buf.getvalue()).decode("ascii") + "\n",
        encoding="utf-8",
    )

    target_dir = tmp_path / "target_processed"
    status = bootstrap_epm_artifacts(
        ApiSettings(
            DATASET_MODE="epm_real",
            DATA_PATH=target_dir,
            ARTIFACTS_SECRET_FILE=secret_file,
        )
    )
    assert status == "extracted:6"
    extracted_audit = json.loads((target_dir / "audit_metrics.json").read_text(encoding="utf-8"))
    assert extracted_audit["dataset_mode"] == "epm_real"

    bad_buf = io.BytesIO()
    with tarfile.open(fileobj=bad_buf, mode="w:gz") as tf:
        info = tarfile.TarInfo(name="../evil.txt")
        payload = b"hack"
        info.size = len(payload)
        tf.addfile(info, io.BytesIO(payload))
    bad_secret = tmp_path / "bad.b64"
    bad_secret.write_text(base64.b64encode(bad_buf.getvalue()).decode("ascii"), encoding="utf-8")

    with pytest.raises(ValueError, match="Disallowed tar entry"):
        extract_artifacts_bundle(bad_secret, tmp_path / "bad_target")


def test_bootstrap_epm_artifacts_requires_epm_real_source(tmp_path: Path) -> None:
    data_dir = tmp_path / "processed"
    data_dir.mkdir()
    _seed_processed_artifacts(data_dir, dataset_mode="synthetic_demo")

    with pytest.raises(FileNotFoundError, match="ARTIFACTS_SECRET_FILE"):
        bootstrap_epm_artifacts(
            ApiSettings(
                DATASET_MODE="epm_real",
                DATA_PATH=data_dir,
                ARTIFACTS_SECRET_FILE=tmp_path / "missing.b64",
            )
        )
