"""Edge-case tests for real EPM quirks, degenerate distributions, API guards, and CLI."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient
from typer.testing import CliRunner

from apps.api.config import settings
from apps.api.deps import get_store
from apps.api.main import app
from apps.api.store import ArtifactStore
from energiq.analytics.end_uses import estimate_end_uses_two_layers
from energiq.analytics.ice import compute_ice_scores
from energiq.analytics.segmentation import segment_households
from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk
from energiq.cli import app as cli_app
from energiq.config import EnergiQConfig
from energiq.features.ami_features import extract_ami_features
from energiq.ingestion.loader import load_raw_tables


def test_epm_semicolon_decimal_comma_ddmmyyyy_and_solar_export_e2e(tmp_path: Path) -> None:
    cfg = EnergiQConfig.load(Path("configs"))
    start = datetime(2026, 10, 1, 0, 0, 0)

    # Multi-file AMI split across two files with semicolon, decimal comma, DD/MM/YYYY, and solar
    lines_p1 = ["household_id;timestamp;active_kwh;energia_exportada;reactive_kwh;voltage_v"]
    lines_p2 = ["household_id;timestamp;active_kwh;energia_exportada;reactive_kwh;voltage_v"]
    for idx in range(96):
        ts = start + timedelta(hours=idx)
        ts_str = ts.strftime("%d/%m/%Y %H:%M:%S")
        hour = ts.hour
        if 10 <= hour <= 14:
            active_str = "-0,32"
            export_str = "0,35"
        elif 18 <= hour <= 20:
            active_str = "0,85"
            export_str = "0,00"
        else:
            active_str = "0,25"
            export_str = "0,00"
        row = f"HH_EPM_01;{ts_str};{active_str};{export_str};0,08;120,4"
        if idx < 48:
            lines_p1.append(row)
        else:
            lines_p2.append(row)

    (tmp_path / "epm_ami_part1.csv").write_text("\n".join(lines_p1) + "\n", encoding="utf-8-sig")
    (tmp_path / "epm_ami_part2.csv").write_text("\n".join(lines_p2) + "\n", encoding="utf-8-sig")
    (tmp_path / "epm_facturas.csv").write_text(
        "household_id;billing_period;bill_amount_cop;tariff_code;subsidy_cop;payment_status;days_overdue\n"
        "HH_EPM_01;2026-09;120000,50;RES_E2;45000,00;al_dia;0\n"
        "HH_EPM_01;2026-10;135000,25;RES_E2;45000,00;al_dia;0\n",
        encoding="utf-8-sig",
    )

    bundle = load_raw_tables(tmp_path, cfg.schema_mapping)
    ami_df = bundle.ami.frame.collect()
    assert ami_df.height == 96
    assert (ami_df["active_kwh"] >= 0.0).all()
    assert ami_df["solar_export_kwh"].sum() > 0.0
    assert bundle.ami.audit.negative_active_kwh_rows > 0

    feat_res = extract_ami_features(bundle.ami.frame, peak_hours=cfg.el_nino.peak_hours)
    hh_row = feat_res.household_features.row(0, named=True)
    assert hh_row["solar_export_kwh"] > 0.0
    assert hh_row["solar_export_share"] > 0.05

    eu_df = estimate_end_uses_two_layers(
        feat_res.household_features,
        feat_res.hourly_profiles,
        cfg.end_use_proxies,
        peak_hours=tuple(cfg.el_nino.peak_hours),
    )
    layer2 = json.loads(eu_df.row(0, named=True)["end_use_layer2_json"])
    solar_item = next(item for item in layer2 if item["key"] == "paneles_solares")
    assert solar_item["signal_status"] == "detectada"
    assert solar_item["max_pct"] > 0

    billing_df = bundle.billing.collect() if bundle.billing is not None else None
    assert billing_df is not None
    assert billing_df["bill_amount_cop"].dtype == pl.Float64
    assert billing_df["bill_amount_cop"].max() == pytest.approx(135000.25, abs=1e-2)


def test_degenerate_distributions_mad_zero_small_cohort_and_single_class() -> None:
    cfg = EnergiQConfig.load(Path("configs"))
    start = datetime(2026, 10, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []

    # HH_QUANT: quantized meter where MAD==0 (most hours exact 0.5), except one clear spike 4.0
    for idx in range(168):
        ts = start + timedelta(hours=idx)
        val = 4.0 if idx == 40 else 0.5
        rows.append({"household_id": "HH_QUANT", "timestamp": ts, "active_kwh": val})

    # HH_CLEAN: zero anomalies and mild peak -> Layer 1 reactive/spikes must be 0.0 (no 4% floor)
    for idx in range(168):
        ts = start + timedelta(hours=idx)
        val = 0.4 if ts.hour in (18, 19, 20) else 0.3
        rows.append({"household_id": "HH_CLEAN", "timestamp": ts, "active_kwh": val})

    # HH_SHORT: insufficient coverage -> ice_score must be None
    for idx in range(24):
        rows.append(
            {
                "household_id": "HH_SHORT",
                "timestamp": start + timedelta(hours=idx),
                "active_kwh": 0.4,
            }
        )

    feat_res = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=(18, 19, 20))
    quant_row = feat_res.household_features.filter(pl.col("household_id") == "HH_QUANT").row(
        0, named=True
    )
    assert quant_row["anomaly_count"] >= 1

    ice_res = compute_ice_scores(feat_res.household_features)
    short_ice = ice_res.scores.filter(pl.col("household_id") == "HH_SHORT").row(0, named=True)
    assert short_ice["ice_score"] is None

    # < 4 sufficient households uses deterministic rule fallback cleanly
    seg_res = segment_households(ice_res.scores, feat_res.hourly_profiles, n_clusters=4)
    assert seg_res.assignments.height == 3
    assert (
        seg_res.assignments.filter(pl.col("household_id") == "HH_SHORT").row(0, named=True)[
            "segment"
        ]
        == "sin_cobertura"
    )

    # Single-class delinquency labels fall back gracefully without crashing
    billing_single = pl.DataFrame(
        {
            "household_id": ["HH_QUANT", "HH_CLEAN"],
            "billing_period": ["2026-10", "2026-10"],
            "bill_amount_cop": [150000.0, 120000.0],
            "subsidy_cop": [0.0, 0.0],
            "payment_status": ["al_dia", "al_dia"],
            "days_overdue": [0, 0],
        }
    )
    risk_res = evaluate_supervised_tariff_risk(billing_single, seg_res.assignments)
    assert risk_res.model_metrics["supervised_model_used"] is False

    # HH_CLEAN without anomalies/reactive_kwh must have 0.0 componente_reactiva_o_picos_pct
    eu_df = estimate_end_uses_two_layers(
        feat_res.household_features, feat_res.hourly_profiles, cfg.end_use_proxies
    )
    clean_eu = eu_df.filter(pl.col("household_id") == "HH_CLEAN").row(0, named=True)
    assert clean_eu["componente_reactiva_o_picos_pct"] == 0.0


def test_api_di_override_validation_privacy_guard_and_real_anomalies(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Seed epm_real artifacts while server settings.DATASET_MODE stays synthetic_demo
    (tmp_path / "audit_metrics.json").write_text(
        json.dumps(
            {
                "dataset_mode": "epm_real",
                "total_households": 1,
                "sufficient_households": 1,
                "insufficient_households": 0,
                "temporal_coverage_days": 10,
                "active_subindices": ["curva_punta", "estabilidad", "carga_base"],
                "has_power_quality": False,
                "sensitivity": [],
                "silhouette_rows": [],
                "assumptions": [],
                "generated_at": "2026-11-30T00:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    pl.DataFrame(
        {
            "household_id": ["HH_REAL_1"],
            "segment": ["pico_nocturno"],
            "segment_label": ["Pico nocturno marcado"],
            "coverage_status": ["sufficient"],
            "ice_score": [61.5],
            "curva_punta": [45.0],
            "estabilidad": [72.0],
            "carga_base": [68.0],
            "calidad_electrica": [None],
            "tariff_risk_score": [35.0],
            "tariff_risk_level": ["medio"],
            "current_bill_cop": [180000.0],
            "projected_bill_increase_cop": [27000.0],
            "days_overdue": [0],
            "monthly_kwh": [210.0],
            "potential_saving_kwh": [15.0],
            "potential_saving_cop": [13350.0],
            "carga_base_pct": [25.0],
            "bloque_diurno_pct": [35.0],
            "pico_nocturno_pct": [36.0],
            "componente_reactiva_o_picos_pct": [4.0],
            "end_use_layer2_json": ["[]"],
        }
    ).write_parquet(tmp_path / "households_ice.parquet")
    pl.DataFrame(
        {
            "household_id": ["HH_REAL_1"] * 24,
            "hour": list(range(24)),
            "household_kwh": [0.3] * 24,
            "segment_avg_kwh": [0.3] * 24,
            "normalized_share": [1.0 / 24.0] * 24,
            "is_anomaly": [h == 19 for h in range(24)],
        }
    ).write_parquet(tmp_path / "hourly_profiles.parquet")
    pl.DataFrame(
        {
            "household_id": ["HH_REAL_1"],
            "timestamp": ["2026-10-08T19:00:00"],
            "hour": [19],
            "observed_kwh": [3.21],
            "expected_kwh": [0.74],
            "z_score": [5.12],
            "reason": ["Pico anómalo real"],
        }
    ).write_parquet(tmp_path / "anomaly_events.parquet")
    pl.DataFrame(
        {
            "household_id": pl.Series([], dtype=pl.String),
            "offer_id": pl.Series([], dtype=pl.String),
            "title": pl.Series([], dtype=pl.String),
            "category": pl.Series([], dtype=pl.String),
            "description": pl.Series([], dtype=pl.String),
            "saving_kwh_month": pl.Series([], dtype=pl.Float64),
            "saving_cop_month": pl.Series([], dtype=pl.Float64),
            "peak_reduction_kw": pl.Series([], dtype=pl.Float64),
            "estimated_cost_cop": pl.Series([], dtype=pl.Int64),
            "rule_reason": pl.Series([], dtype=pl.String),
        }
    ).write_parquet(tmp_path / "recommendations.parquet")

    app.dependency_overrides[get_store] = lambda: ArtifactStore(tmp_path)
    try:
        monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
        client = TestClient(app)

        # Privacy guard blocks serving epm_real when server is locked to synthetic_demo
        for endpoint in (
            "/api/diagnostics/data-status",
            "/api/portfolio/summary",
            "/api/households/HH_REAL_1",
            "/api/exports/ice-table.csv",
        ):
            resp = client.get(endpoint)
            assert resp.status_code == 403

        # In epm_real mode, real anomaly events (z_score != 3.6) are served
        monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")
        detail = client.get("/api/households/HH_REAL_1")
        assert detail.status_code == 200
        anomalies = detail.json()["anomalies"]
        assert len(anomalies) == 1
        assert anomalies[0]["timestamp"] == "2026-10-08T19:00:00"
        assert anomalies[0]["z_score"] == 5.12

        # 422 validation checks
        assert client.get("/api/portfolio/households?min_ice=80&max_ice=20").status_code == 422
        assert client.get("/api/portfolio/households?sort_by=invalid_col").status_code == 422

        # Missing households_ice.parquet returns 503 cleanly even if audit_metrics.json exists
        (tmp_path / "households_ice.parquet").unlink()
        assert client.get("/api/portfolio/summary").status_code == 503
        assert client.get("/api/exports/ice-table.csv").status_code == 503
    finally:
        app.dependency_overrides.clear()


def test_cli_validation_and_missing_raw_dir(tmp_path: Path) -> None:
    runner = CliRunner()

    bad_mode = runner.invoke(
        cli_app,
        ["run", "--raw-dir", str(tmp_path), "--dataset-mode", "invalid_mode"],
    )
    assert bad_mode.exit_code != 0

    missing_audit = runner.invoke(
        cli_app,
        ["audit", "--raw-dir", str(tmp_path / "nonexistent"), "--config-dir", "configs"],
    )
    assert missing_audit.exit_code == 1
    assert "error" in missing_audit.output.lower()
