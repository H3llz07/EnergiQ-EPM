import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.config import settings
from apps.api.main import app


def _seed_full_artifacts(data_dir: Path, dataset_mode: str = "synthetic_demo") -> None:
    audit_metrics = {
        "dataset_mode": dataset_mode,
        "total_households": 2,
        "sufficient_households": 2,
        "insufficient_households": 0,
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
                "mean_rank_shift": 0.5,
                "top_20_agreement": 1.0,
            },
        ],
        "silhouette_rows": [
            {
                "segment": "pico_nocturno",
                "label": "Pico nocturno marcado",
                "count": 2,
                "silhouette": 0.61,
            }
        ],
        "assumptions": ["Tarifa base 890 COP/kWh", "Ventana punta 18:00-20:59"],
        "generated_at": "2026-11-30T18:00:00Z",
    }
    (data_dir / "audit_metrics.json").write_text(json.dumps(audit_metrics), encoding="utf-8")

    layer2 = json.dumps(
        [
            {
                "key": "refrigeracion_standby",
                "label": "Refrigeración y consumo continuo (base)",
                "min_pct": 24,
                "max_pct": 38,
                "is_orientative_proxy": True,
            }
        ],
        ensure_ascii=False,
    )

    households_df = pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0002"],
            "segment": ["pico_nocturno", "eficiente_estable"],
            "segment_label": ["Pico nocturno marcado", "Eficiente estable"],
            "coverage_status": ["sufficient", "sufficient"],
            "ice_score": [54.0, 82.0],
            "curva_punta": [40.0, 86.0],
            "estabilidad": [62.0, 80.0],
            "carga_base": [65.0, 78.0],
            "calidad_electrica": [58.0, 88.0],
            "tariff_risk_score": [72.0, 22.0],
            "tariff_risk_level": ["alto", "bajo"],
            "current_bill_cop": [267000.0, 160200.0],
            "projected_bill_increase_cop": [40050.0, 24030.0],
            "days_overdue": [15, 0],
            "monthly_kwh": [300.0, 180.0],
            "peak_kw": [1.0, 0.5],
            "potential_saving_kwh": [27.0, 12.0],
            "potential_saving_cop": [24030.0, 10680.0],
            "carga_base_pct": [25.0, 30.0],
            "bloque_diurno_pct": [35.0, 40.0],
            "pico_nocturno_pct": [32.0, 22.0],
            "componente_reactiva_o_picos_pct": [8.0, 8.0],
            "end_use_layer2_json": [layer2, layer2],
        }
    )
    households_df.write_parquet(data_dir / "households_ice.parquet")

    hourly_rows = []
    for hid in ("HH_0001", "HH_0002"):
        for h in range(24):
            kw = 1.0 if (hid == "HH_0001" and h in (18, 19, 20)) else 0.35
            hourly_rows.append(
                {
                    "household_id": hid,
                    "hour": h,
                    "household_kwh": kw,
                    "segment_avg_kwh": 0.45,
                    "normalized_share": 1.0 / 24.0,
                    "is_anomaly": hid == "HH_0001" and h == 19,
                }
            )
    pl.DataFrame(hourly_rows).write_parquet(data_dir / "hourly_profiles.parquet")

    pl.DataFrame(
        {
            "household_id": ["HH_0001"],
            "timestamp": ["2026-10-05T19:00:00"],
            "hour": [19],
            "observed_kwh": [2.45],
            "expected_kwh": [0.95],
            "z_score": [4.25],
            "reason": ["Pico anómalo de consumo horario por encima de la mediana robusta (MAD)"],
        }
    ).write_parquet(data_dir / "anomaly_events.parquet")

    recs_df = pl.DataFrame(
        {
            "household_id": ["HH_0001", "HH_0001", "HH_0002"],
            "offer_id": ["OFF_PEAK_SHIFT", "OFF_LED_UPGRADE", "OFF_STANDBY_AUDIT"],
            "title": [
                "Desplazamiento de cargas fuera de punta",
                "Migración a iluminación LED",
                "Control de consumo fantasma",
            ],
            "category": ["flexibilidad", "eficiencia", "eficiencia"],
            "description": ["Desc 1", "Desc 2", "Desc 3"],
            "saving_kwh_month": [18.0, 9.0, 12.0],
            "saving_cop_month": [16020.0, 8010.0, 10680.0],
            "peak_reduction_kw": [0.22, 0.08, 0.04],
            "estimated_cost_cop": [0, 120000, 95000],
            "rule_reason": ["Margen en punta", "Iluminación nocturna", "Standby nocturno"],
        }
    )
    recs_df.write_parquet(data_dir / "recommendations.parquet")


def test_el_nino_simulate_and_zero_adoption(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="epm_real")
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")

    client = TestClient(app)
    zero_resp = client.post(
        "/api/portfolio/el-nino/simulate",
        json={
            "preset": "personalizado",
            "adoption_rate": 0.0,
            "peak_shift_pct": 0.25,
            "tariff_increase_pct": 0.15,
            "horizon_months": 6,
        },
    )
    assert zero_resp.status_code == 200
    zero_data = zero_resp.json()
    assert zero_data["dataset_mode"] == "epm_real"
    assert zero_data["sample_avoided_peak_mw"] == 0.0
    assert zero_data["sample_saved_gwh"] == 0.0
    assert len(zero_data["hourly_curve"]) == 24

    base_resp = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert base_resp.status_code == 200
    base_data = base_resp.json()
    assert base_data["sample_avoided_peak_mw"] > 0.0
    assert base_data["protected_households_from_mora"] >= 0
    assert base_data["equivalent_peak_homes"] > 0
    assert len(base_data["segment_contributions"]) >= 1


def test_household_detail_simulate_explain_and_404(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="synthetic_demo")
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    client = TestClient(app)

    detail_resp = client.get("/api/households/HH_0001")
    assert detail_resp.status_code == 200
    detail = detail_resp.json()
    assert detail["dataset_mode"] == "synthetic_demo"
    assert detail["household_id"] == "HH_0001"
    assert detail["subindices"]["curva_punta"] == 40.0
    assert detail["tariff_risk"]["level"] == "alto"
    assert 0.0 <= detail["tariff_risk"]["delinquency_probability"] <= 1.0
    assert len(detail["hourly_curve"]) == 24
    assert len(detail["anomalies"]) >= 1
    assert len(detail["end_uses"]["layer_2_orientative"]) == 1
    assert 1 <= len(detail["recommendations"]) <= 3

    sim_resp = client.post(
        "/api/households/HH_0001/simulate",
        json={"selected_offer_ids": ["OFF_PEAK_SHIFT"]},
    )
    assert sim_resp.status_code == 200
    sim_data = sim_resp.json()
    assert sim_data["saving_kwh_month"] == pytest.approx(18.0, rel=1e-3)
    assert sim_data["projected_ice_score"] >= detail["ice_score"]

    exp_resp = client.post(
        "/api/households/HH_0001/explain",
        json={"question_key": "why_ice", "selected_offer_ids": ["OFF_PEAK_SHIFT"]},
    )
    assert exp_resp.status_code == 200
    assert exp_resp.json()["key_numbers"]["ice_score"] == 54.0

    not_found = client.get("/api/households/UNKNOWN_ID")
    assert not_found.status_code == 404
    assert "no encontrado" in not_found.json()["detail"].lower()


def test_exports_csv_and_missing_artifacts_503(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path)
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    client = TestClient(app)

    ice_csv = client.get("/api/exports/ice-table.csv")
    assert ice_csv.status_code == 200
    assert "text/csv" in ice_csv.headers["content-type"]
    assert "household_id" in ice_csv.text
    assert "ice_score" in ice_csv.text
    assert "HH_0001" in ice_csv.text

    nino_csv = client.get("/api/exports/el-nino.csv")
    assert nino_csv.status_code == 200
    assert "Conservador" in nino_csv.text
    assert "Base" in nino_csv.text

    empty_dir = tmp_path / "empty"
    empty_dir.mkdir()
    monkeypatch.setattr(settings, "DATA_PATH", empty_dir)
    assert client.get("/api/households/HH_0001").status_code == 503
