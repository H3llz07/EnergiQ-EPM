import json
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.config import settings
from apps.api.main import app
from energiq.analytics.campaigns import (
    build_app_campaign_payload,
    build_campaign_csv_text,
    build_household_financial_index,
    compute_optimal_send_hour,
    compute_payback_months,
)
from energiq.analytics.simulation import (
    NARE_GUATAPE_GWH_PER_MM3,
    UPME_EFFICIENCY_TCO2_PER_MWH,
    UPME_SIN_AVG_TCO2_PER_MWH,
    compute_hydro_thermal_equivalency,
    simulate_el_nino,
)
from energiq.config import EnergiQConfig


def test_payback_and_optimal_send_hour_helpers() -> None:
    assert compute_payback_months(0, 15000.0) == 0
    assert compute_payback_months(4500000, 150000.0) == 30
    assert compute_payback_months(120000, 14000.0) == 9
    assert compute_payback_months(120000, 0.0) is None

    assert compute_optimal_send_hour(0) == 23
    assert compute_optimal_send_hour(14) == 13
    assert compute_optimal_send_hour(21) == 20
    assert compute_optimal_send_hour(None, peak_hours=(18, 19, 20, 21)) == 17


def test_campaign_payload_priority_zero_cost_and_csv_sanitization() -> None:
    households_df = pl.DataFrame(
        {
            "household_id": ["H_CREG", "H_MORA", "H_OPT"],
            "segment_label": ["Carga base elevada", "Pico nocturno", "Eficiente estable"],
            "coverage_status": ["sufficient", "sufficient", "sufficient"],
            "tariff_risk_level": ["medio", "alto", "bajo"],
            "creg_band": ["recargo_gt_110", "neutral_90_110", "neutral_90_110"],
            "creg_ratio_pct": [125.0, 98.0, 92.0],
            "personal_peak_hour": [14, 21, 0],
        }
    )
    recs_df = pl.DataFrame(
        {
            "household_id": ["H_CREG", "H_MORA", "H_OPT", "H_OPT"],
            "offer_id": ["SOLAR", "PREPAGO", "SOLAR", "SOLAR_COMUNITARIA"],
            "title": [
                "=SUM(1,1) Solar",
                "Energía prepago",
                "Solar",
                "Solar comunitaria (VPP)",
            ],
            "estimated_cost_cop": [4500000, 0, 4500000, 0],
            "saving_kwh_month": [40.0, 18.0, 35.0, 20.0],
            "saving_cop_month": [32000.0, 14400.0, 28000.0, 16000.0],
        }
    )

    fin_index = build_household_financial_index(recs_df)
    assert fin_index["H_OPT"]["top_offer_cost_cop"] == 4500000
    assert fin_index["H_OPT"]["top_offer_payback_months"] == 161
    assert fin_index["H_OPT"]["zero_cost_offers_count"] == 1

    full_payload = build_app_campaign_payload(households_df, recs_df, zero_cost_only=False)
    assert full_payload["total_households"] == 3
    assert full_payload["creg_surcharge_households"] == 1
    assert full_payload["zero_cost_households"] == 1
    assert [item["household_id"] for item in full_payload["items"]] == [
        "H_CREG",
        "H_MORA",
        "H_OPT",
    ]
    assert full_payload["items"][0]["priority_tier"] == "critica_creg"
    assert full_payload["items"][0]["optimal_send_hour"] == 13
    assert full_payload["items"][2]["optimal_send_hour"] == 23

    zero_payload = build_app_campaign_payload(households_df, recs_df, zero_cost_only=True)
    assert zero_payload["total_households"] == 2
    assert [item["household_id"] for item in zero_payload["items"]] == ["H_MORA", "H_OPT"]
    assert all(item["estimated_cost_cop"] == 0 for item in zero_payload["items"])

    csv_text = build_campaign_csv_text(full_payload["items"])
    assert "optimal_send_hour" in csv_text
    assert "'=SUM(1,1) Solar" in csv_text


def test_hydro_thermal_equivalency_and_simulate_el_nino() -> None:
    zero_eq = compute_hydro_thermal_equivalency(0.0)
    assert zero_eq == {
        "hydro_water_preserved_m3": 0.0,
        "hydro_olympic_pools_equiv": 0.0,
        "co2_avoided_tons_marginal": 0.0,
        "co2_avoided_tons_sin_avg": 0.0,
    }

    eq = compute_hydro_thermal_equivalency(1.0)
    assert eq["hydro_water_preserved_m3"] == pytest.approx(
        round(1_000_000.0 / NARE_GUATAPE_GWH_PER_MM3, 0), abs=1.0
    )
    assert eq["co2_avoided_tons_marginal"] == pytest.approx(
        1000.0 * UPME_EFFICIENCY_TCO2_PER_MWH, abs=0.1
    )
    assert eq["co2_avoided_tons_sin_avg"] == pytest.approx(
        1000.0 * UPME_SIN_AVG_TCO2_PER_MWH, abs=0.1
    )

    cfg = EnergiQConfig.load(Path("configs"))
    hh_df = pl.DataFrame(
        {
            "household_id": ["H1", "H2"],
            "coverage_status": ["sufficient", "sufficient"],
            "monthly_kwh": [250.0, 300.0],
            "peak_kw": [0.9, 1.1],
            "tariff_risk_score": [60.0, 25.0],
            "tariff_risk_level": ["alto", "bajo"],
            "current_bill_cop": [200000.0, 240000.0],
        }
    )
    res_base = simulate_el_nino(hh_df, None, {"preset": "base"}, cfg.el_nino)
    assert res_base["hydro_water_preserved_m3"] > 0.0
    assert res_base["hydro_olympic_pools_equiv"] > 0.0
    assert res_base["co2_avoided_tons_marginal"] > res_base["co2_avoided_tons_sin_avg"] > 0.0
    assert any("Nare–Guatapé" in line for line in res_base["assumptions"])
    assert any("UPME 000085" in line for line in res_base["assumptions"])

    res_zero = simulate_el_nino(
        hh_df,
        None,
        {"preset": "personalizado", "adoption_rate": 0.0, "peak_shift_pct": 0.22},
        cfg.el_nino,
    )
    assert res_zero["hydro_water_preserved_m3"] == 0.0
    assert res_zero["co2_avoided_tons_marginal"] == 0.0


def test_api_campaign_financial_filters_and_hydro_simulation(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "audit_metrics.json").write_text(
        json.dumps(
            {
                "dataset_mode": "epm_real",
                "total_households": 2,
                "sufficient_households": 2,
                "insufficient_households": 0,
                "temporal_coverage_days": 30,
                "active_subindices": ["curva_punta", "estabilidad", "carga_base"],
                "has_power_quality": False,
                "sensitivity": [],
                "silhouette_rows": [],
                "assumptions": ["Cohorte real"],
                "generated_at": "2026-12-02T20:00:00Z",
            }
        ),
        encoding="utf-8",
    )
    pl.DataFrame(
        {
            "household_id": ["H01", "H16"],
            "segment": ["eficiente_estable", "carga_base_elevada"],
            "segment_label": ["Eficiente estable", "Carga base elevada"],
            "coverage_status": ["sufficient", "sufficient"],
            "ice_score": [72.0, 49.0],
            "tariff_risk_score": [22.0, 74.0],
            "tariff_risk_level": ["bajo", "alto"],
            "monthly_kwh": [180.0, 290.0],
            "peak_kw": [0.6, 1.1],
            "potential_saving_kwh": [18.0, 32.0],
            "potential_saving_cop": [14000.0, 25000.0],
            "personal_peak_hour": [14, 21],
            "creg_band": ["neutral_90_110", "recargo_gt_110"],
            "creg_ratio_pct": [96.0, 121.0],
            "current_bill_cop": [140000.0, 230000.0],
        }
    ).write_parquet(tmp_path / "households_ice.parquet")

    pl.DataFrame(
        {
            "household_id": ["H01", "H16"],
            "offer_id": ["SOLAR", "PREPAGO"],
            "title": ["Solar", "Energía prepago"],
            "category": ["autogeneracion", "gestion_pago"],
            "description": ["Paneles", "Prepago"],
            "saving_kwh_month": [40.0, 22.0],
            "saving_cop_month": [32000.0, 18000.0],
            "peak_reduction_kw": [0.25, 0.12],
            "estimated_cost_cop": [4500000, 0],
            "rule_reason": ["Techo", "Mora"],
        }
    ).write_parquet(tmp_path / "recommendations.parquet")

    monkeypatch.setattr(settings, "DATA_PATH", tmp_path)
    monkeypatch.setattr(settings, "DATASET_MODE", "epm_real")
    client = TestClient(app)

    hh_resp = client.get(
        "/api/portfolio/households",
        params={"zero_cost_only": "true", "creg_band": "recargo_gt_110"},
    )
    assert hh_resp.status_code == 200
    hh_data = hh_resp.json()
    assert hh_data["total"] == 1
    assert hh_data["items"][0]["household_id"] == "H16"
    assert hh_data["items"][0]["top_offer_payback_months"] == 0
    assert hh_data["items"][0]["zero_cost_offers_count"] == 1
    assert hh_data["items"][0]["personal_peak_hour"] == 21

    camp_resp = client.get("/api/portfolio/campaign")
    assert camp_resp.status_code == 200
    camp_data = camp_resp.json()
    assert camp_data["total_households"] == 2
    assert camp_data["items"][0]["household_id"] == "H16"
    assert camp_data["items"][0]["optimal_send_hour"] == 20
    assert len(camp_data["send_hour_distribution"]) == 2

    csv_resp = client.get("/api/exports/campaign.csv", params={"zero_cost_only": "true"})
    assert csv_resp.status_code == 200
    assert "text/csv" in csv_resp.headers["content-type"]
    assert csv_resp.content.startswith(b"\xef\xbb\xbf")
    csv_body = csv_resp.content.decode("utf-8-sig")
    assert "H16" in csv_body
    assert "H01" not in csv_body

    nino_resp = client.post("/api/portfolio/el-nino/simulate", json={"preset": "base"})
    assert nino_resp.status_code == 200
    nino_data = nino_resp.json()
    assert nino_data["hydro_water_preserved_m3"] > 0.0
    assert nino_data["hydro_olympic_pools_equiv"] > 0.0
    assert nino_data["co2_avoided_tons_marginal"] > 0.0
    assert nino_data["co2_avoided_tons_sin_avg"] > 0.0
