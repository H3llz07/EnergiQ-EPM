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
            "days_observed": [30, 30],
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
    assert base_data["sample_high_risk_households"] is not None
    assert 0 <= base_data["sample_high_risk_households"] <= base_data["sample_households"]
    assert (
        0
        <= base_data["protected_households_from_mora"]
        <= base_data["projected_high_risk_households"]
    )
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


def test_el_nino_csv_fallback_blocks_synthetic_demo_privacy_bypass(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    empty_data = tmp_path / "empty_data"
    empty_data.mkdir()
    outputs_dir = tmp_path / "outputs"
    outputs_dir.mkdir()
    (outputs_dir / "escenarios_el_nino.csv").write_text(
        "escenario,cohorte_mw_evitados_punta\nBase,4.352\n",
        encoding="utf-8",
    )

    monkeypatch.setattr(settings, "DATA_PATH", empty_data)
    monkeypatch.setattr(settings, "OUTPUTS_PATH", outputs_dir)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")

    client = TestClient(app)
    res = client.get("/api/exports/el-nino.csv")
    assert res.status_code == 503


def test_csv_exports_sanitize_formula_injection_while_preserving_numbers(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="synthetic_demo")
    # Inject malicious formula payloads and legitimate negative float into artifacts
    hh_path = tmp_path / "households_ice.parquet"
    hh_df = pl.read_parquet(hh_path).with_columns(
        pl.Series("segment_label", ["=CMD|' /C calc'!A0", "@SUM(1+1)"]),
        pl.Series("ice_score", [-0.42, 82.0]),
    )
    hh_df.write_parquet(hh_path)

    recs_path = tmp_path / "recommendations.parquet"
    recs_df = pl.read_parquet(recs_path).with_columns(
        pl.Series("rule_reason", ["+2+3", "-1+1", "\tcmd"]),
        pl.Series("trigger_signal_label", ["Señal A", "Señal B", "Señal C"]),
        pl.Series("is_official_epm", [True, True, False]),
        pl.Series("priority_rank", [1, 2, 1]),
        pl.Series("projected_ice_delta", [3.0, 2.0, 1.5]),
    )
    recs_df.write_parquet(recs_path)

    outputs_dir = tmp_path / "outputs"
    outputs_dir.mkdir()
    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "OUTPUTS_PATH", outputs_dir)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")

    client = TestClient(app)
    ice_csv = client.get("/api/exports/ice-table.csv")
    assert ice_csv.status_code == 200
    assert "'=CMD|' /C calc'!A0" in ice_csv.text
    assert "'@SUM(1+1)" in ice_csv.text
    assert ",-0.42," in ice_csv.text
    assert "',-0.42" not in ice_csv.text

    port_csv = client.get("/api/exports/portafolio.csv")
    assert port_csv.status_code == 200
    assert "'+2+3" in port_csv.text
    assert "'-1+1" in port_csv.text
    assert "'\tcmd" in port_csv.text


def test_ci90_signed_attributions_slice_alignment_and_non_list_json_resilience(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="synthetic_demo")
    hh_path = tmp_path / "households_ice.parquet"
    signed_json = json.dumps(
        [
            {
                "feature": "_prior_overdue_norm",
                "label": "Historial de atraso en periodo previo",
                "contribution": 0.42,
                "direction": "increases_risk",
            },
            {
                "feature": "load_factor",
                "label": "Alta uniformidad del perfil horario",
                "contribution": -0.09,
                "direction": "reduces_risk",
            },
        ],
        ensure_ascii=False,
    )
    hh_df = pl.read_parquet(hh_path).with_columns(
        pl.Series("risk_drivers_json", [signed_json, '{"unexpected": "object"}']),
        pl.Series(
            "end_use_layer2_json",
            [
                pl.read_parquet(hh_path)["end_use_layer2_json"][0],
                '{"not": "a list"}',
            ],
        ),
    )
    hh_df.write_parquet(hh_path)

    # Seed 4 recommendations for HH_0001; API must align slice [:3] across detail & simulate
    recs_df = pl.DataFrame(
        {
            "household_id": ["HH_0001"] * 4,
            "offer_id": ["OFF_1", "OFF_2", "OFF_3", "OFF_4"],
            "title": ["O1", "O2", "O3", "O4"],
            "category": ["flexibilidad"] * 4,
            "description": ["D1", "D2", "D3", "D4"],
            "saving_kwh_month": [10.0, 8.0, 6.0, 50.0],
            "saving_cop_month": [7700.0, 6160.0, 4620.0, 38500.0],
            "peak_reduction_kw": [0.1, 0.08, 0.05, 0.4],
            "estimated_cost_cop": [0, 0, 0, 0],
            "rule_reason": ["R1", "R2", "R3", "R4"],
        }
    )
    recs_df.write_parquet(tmp_path / "recommendations.parquet")

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
    client = TestClient(app)

    nino_res = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert nino_res.status_code == 200
    nino_data = nino_res.json()
    assert "avoided_peak_mw_ci90" in nino_data
    assert "saved_gwh_ci90" in nino_data
    assert nino_data["avoided_peak_mw_ci90"]["lower"] <= nino_data["cohort_avoided_peak_mw"]
    assert nino_data["cohort_avoided_peak_mw"] <= nino_data["avoided_peak_mw_ci90"]["upper"]

    hh1_res = client.get("/api/households/HH_0001")
    assert hh1_res.status_code == 200
    hh1_data = hh1_res.json()
    assert len(hh1_data["recommendations"]) == 3
    attrs = hh1_data["tariff_risk"]["risk_driver_attributions"]
    assert len(attrs) == 2
    assert attrs[0]["direction"] == "increases_risk"
    assert attrs[1]["direction"] == "reduces_risk"
    assert hh1_data["tariff_risk"]["risk_drivers"][0] == "Historial de atraso en periodo previo"

    # OFF_4 is outside the top-3 slice, so simulate must ignore it
    sim_res = client.post(
        "/api/households/HH_0001/simulate",
        json={"selected_offer_ids": ["OFF_1", "OFF_4"]},
    )
    assert sim_res.status_code == 200
    assert sim_res.json()["selected_offer_ids"] == ["OFF_1"]

    # Non-list JSON in HH_0002 must not raise 500
    hh2_res = client.get("/api/households/HH_0002")
    assert hh2_res.status_code == 200
    assert hh2_res.json()["end_uses"]["layer_2_orientative"] == []
    assert hh2_res.json()["tariff_risk"]["risk_driver_attributions"] == []


def test_household_detail_prioritizes_top_24_anomalies_and_days_observed(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="synthetic_demo")
    # Seed 28 anomalies for HH_0001 with varied |z_score| and tied severities
    anomalies_rows = []
    for idx in range(28):
        # First 4 share z_score=5.0 or -5.0 to test tie-breaking by timestamp desc
        if idx < 4:
            z_val = -5.0 if idx % 2 == 0 else 5.0
        else:
            z_val = 2.0 + (idx * 0.08)
        anomalies_rows.append(
            {
                "household_id": "HH_0001",
                "timestamp": f"2026-10-{idx + 1:02d}T19:00:00",
                "hour": 19,
                "observed_kwh": 2.5,
                "expected_kwh": 0.9,
                "z_score": z_val,
                "reason": "Pico anómalo",
            }
        )
    pl.DataFrame(anomalies_rows).write_parquet(tmp_path / "anomaly_events.parquet")

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
    client = TestClient(app)

    resp = client.get("/api/households/HH_0001")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["days_observed"] == 30
    assert payload["anomaly_total_count"] == 28
    assert len(payload["anomalies"]) == 24

    # Top 4 must have |z_score| == 5.0 ordered newest timestamp first
    top_four = payload["anomalies"][:4]
    assert [abs(ev["z_score"]) for ev in top_four] == [5.0, 5.0, 5.0, 5.0]
    assert [ev["timestamp"] for ev in top_four] == [
        "2026-10-04T19:00:00",
        "2026-10-03T19:00:00",
        "2026-10-02T19:00:00",
        "2026-10-01T19:00:00",
    ]
    # Remaining events must be non-increasing by |z_score|
    abs_scores = [abs(ev["z_score"]) for ev in payload["anomalies"]]
    assert abs_scores == sorted(abs_scores, reverse=True)

    # El Nino segment_contributions must expose avg_peak_kw
    nino_resp = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert nino_resp.status_code == 200
    for seg in nino_resp.json()["segment_contributions"]:
        assert seg["avg_peak_kw"] is not None
        assert seg["avg_peak_kw"] >= 0.0


def test_block_b_api_exposes_24h_creg_cop_and_nilm_link(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _seed_full_artifacts(tmp_path, dataset_mode="synthetic_demo")
    hh_path = tmp_path / "households_ice.parquet"
    hh_df = pl.read_parquet(hh_path).with_columns(
        pl.Series("personal_peak_hour", [19, 10]),
        pl.Series("personal_peak_kw", [1.0, 0.6]),
        pl.Series("peak_regime", ["punta_sin", "manana"]),
        pl.Series("creg_meta_daily_kwh", [8.5, 6.0]),
        pl.Series("creg_recent_daily_kwh", [10.2, 5.2]),
        pl.Series("creg_ratio_pct", [120.0, 86.7]),
        pl.Series("creg_band", ["recargo_gt_110", "credito_lt_90"]),
        pl.Series("creg_excess_kwh_month", [25.5, 0.0]),
        pl.Series("creg_surcharge_factor", [1.30, 1.30]),
        pl.Series("carga_base_kwh_month", [75.0, 54.0]),
        pl.Series("carga_base_cop_month", [60000.0, 43200.0]),
    )
    hh_df.write_parquet(hh_path)
    recs_path = tmp_path / "recommendations.parquet"
    recs_df = pl.read_parquet(recs_path).with_columns(
        pl.Series("trigger_signal_label", ["Señal A", "Señal B", "Señal C"]),
        pl.Series("projected_ice_delta", [3.0, 2.0, 1.5]),
        pl.Series(
            "linked_nilm_signal_key",
            ["iluminacion_entretenimiento", "iluminacion_entretenimiento", "refrigeracion_standby"],
        ),
    )
    recs_df.write_parquet(recs_path)

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")
    client = TestClient(app)

    hh_resp = client.get("/api/households/HH_0001")
    assert hh_resp.status_code == 200
    hh = hh_resp.json()
    assert hh["personal_peak_hour"] == 19
    assert hh["peak_regime"] == "punta_sin"
    assert hh["creg_101_120"]["band"] == "recargo_gt_110"
    assert hh["end_uses"]["layer_1_measured"]["carga_base_kwh_month"] == 75.0
    assert hh["recommendations"][0]["linked_nilm_signal_key"] == "iluminacion_entretenimiento"

    nino_resp = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert nino_resp.status_code == 200
    nino = nino_resp.json()
    assert nino["cohort_saved_cop"] > 0.0
    assert nino["sample_creg_surcharge_households"] == 1
    assert nino["creg_surcharge_cop_avoided"] >= 0.0

    nino_csv = client.get("/api/exports/el-nino.csv")
    assert "cohorte_mw_ci90_inf" in nino_csv.text
    assert "cohorte_recargo_creg_evitado_cop" in nino_csv.text
    port_csv = client.get("/api/exports/portafolio.csv")
    assert "senal_nilm_capa2" in port_csv.text


def test_sanitize_csv_cell_blocks_leading_whitespace_formula_bypass() -> None:
    from energiq.contracts import sanitize_csv_cell

    assert sanitize_csv_cell("  =CMD()").startswith("'")
    assert sanitize_csv_cell("  +2+3").startswith("'")
    assert sanitize_csv_cell("  -1+1").startswith("'")
    assert sanitize_csv_cell("  @SUM(A1)").startswith("'")
    assert sanitize_csv_cell("-0.42") == "-0.42"
    assert sanitize_csv_cell("  -0.42") == "  -0.42"
