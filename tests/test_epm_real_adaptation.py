"""Unit and integration tests for real EPM schema adaptation, 6+2 portfolio, and portafolio.csv."""

import json
from datetime import datetime, timedelta
from pathlib import Path

import polars as pl
import pytest
from fastapi.testclient import TestClient

from apps.api.config import settings
from apps.api.main import app
from energiq.analytics.recommendations import build_portfolio_csv_text, generate_recommendations
from energiq.analytics.tariff_risk import evaluate_supervised_tariff_risk
from energiq.config import EnergiQConfig
from energiq.features.ami_features import extract_ami_features
from energiq.ingestion.loader import load_raw_tables


def _write_mini_epm_raw(tmp_path: Path) -> Path:
    """Create a realistic miniature EPM raw dataset reproducing all real-world quirks."""
    raw_dir = tmp_path / "epm_raw"
    raw_dir.mkdir(parents=True, exist_ok=True)

    # 1. consumos.csv: H01 (120V bifasic), H15 (prosumer 240V), H18 (240V with 0V dropouts)
    base_dt = datetime(2026, 8, 1, 0, 0, 0)
    ami_rows = []
    for h_idx in range(100):
        ts = (base_dt + timedelta(hours=h_idx)).strftime("%Y-%m-%d %H:%M:%S")
        hr = h_idx % 24
        # H01: bifasic 120V/120V
        ami_rows.append(f"H01,{ts},0.18,0.0,0.03,0.01,0.01,0.01,0.4,0.5,0,120,118,0")
        # H15: solar prosumer, 240V only in va (vb=0)
        inj = 0.35 if 10 <= hr <= 15 else 0.0
        cons = 0.05 if 10 <= hr <= 15 else 0.28
        ami_rows.append(f"H15,{ts},{cons},{inj},0.01,0.0,0.12,0.12,0.6,0.0,0,240,0,0")
        # H18: 240V only in va, with 10 hours of 0V telemetry dropouts while cons > 0
        va_h18 = 0 if h_idx < 10 else 240
        ami_rows.append(f"H18,{ts},0.24,0.0,0.08,0.02,0.01,0.02,0.7,0.0,0,{va_h18},0,0")

    (raw_dir / "consumos.csv").write_text(
        "id_service,date,cons,injec,reactive_in,reactive_in_ex,reactive_cap,reactive_ex,ia,ib,ic,va,vb,vc\n"
        + "\n".join(ami_rows)
        + "\n",
        encoding="utf-8",
    )

    # 2. cuentas.csv (no stratum/municipality)
    (raw_dir / "cuentas.csv").write_text(
        "id_account,account_category,id_service\nC01,Natural,H01\nC15,Natural,H15\nC18,Natural,H18\n",
        encoding="utf-8",
    )

    # 3. facturas.csv: 3x duplicated concepts, Cancelada bill, matured + unmatured cycles
    concept_item_1 = [
        {
            "concept": "Subsidios",
            "quantity": 1,
            "unit_value": -10000.0,
            "total": -10000.0,
            "asic_code": "FRT1",
        },
        {
            "concept": "Energía activa",
            "quantity": 100.0,
            "unit_value": 770.0,
            "total": 77000.0,
            "asic_code": "FRT1",
        },
        {
            "concept": "Energía reactiva en exceso",
            "quantity": 10.0,
            "unit_value": 300.0,
            "total": 3000.0,
            "asic_code": "FRT1",
        },
    ]
    tripled_1 = repr(concept_item_1 * 3).replace('"', "'")

    concept_item_h15 = [
        {
            "concept": "Subsidios",
            "quantity": 1,
            "unit_value": -7000.0,
            "total": -7000.0,
            "asic_code": "FRT2",
        },
        {
            "concept": "Energía activa",
            "quantity": 95.0,
            "unit_value": 770.0,
            "total": 73150.0,
            "asic_code": "FRT2",
        },
        {
            "concept": "Energía reactiva en exceso",
            "quantity": 500.0,
            "unit_value": 300.0,
            "total": 150000.0,
            "asic_code": "FRT2",
        },
        {
            "concept": "Intereses mora",
            "quantity": 1,
            "unit_value": 4500.0,
            "total": 4500.0,
            "asic_code": "FRT2",
        },
    ]
    tripled_h15 = repr(concept_item_h15 * 3).replace('"', "'")

    fact_lines = [
        "id_service,id_account,date,date_expiration,date_payment,state,payment_value,concepts,platform_payments",
        # H01: cancelled bill (must be excluded) + matured paid on time + unmatured Sep bill
        f'H01,C01,2026-07-10,2026-07-18,,Cancelada,99999.0,"{tripled_1}",',
        f'H01,C01,2026-08-13,2026-08-20,2026-08-18,Pagada,70000.0,"{tripled_1}",',
        f'H01,C01,2026-09-08,2026-09-15,,Pendiente,70000.0,"{tripled_1}",',
        # H15: matured unpaid bill (25 days overdue at 2026-09-14)
        f'H15,C15,2026-07-10,2026-07-18,,Pendiente,220650.0,"{tripled_h15}",',
        f'H15,C15,2026-08-13,2026-08-20,,Pendiente,220650.0,"{tripled_h15}",',
        # H18: matured paid on time
        f'H18,C18,2026-08-13,2026-08-20,2026-08-15,Pagada,70000.0,"{tripled_1}",',
        f'H18,C18,2026-09-08,2026-09-15,,Pendiente,70000.0,"{tripled_1}",',
    ]
    (raw_dir / "facturas.csv").write_text("\n".join(fact_lines) + "\n", encoding="utf-8")

    # 4. dias_mora.csv + fecha_pago.csv -> cutoff date = 2026-09-14
    (raw_dir / "dias_mora.csv").write_text(
        "id_bill,due_date,days\nF0001,2026-06-18,88\nF0002,2026-08-20,25\n",
        encoding="utf-8",
    )
    (raw_dir / "fecha_pago.csv").write_text(
        "id_bill,id_service\nF0001,H15\nF0002,H15\n",
        encoding="utf-8",
    )
    return raw_dir


def test_epm_loader_dedups_concepts_filters_cancelada_and_excludes_zero_voltage(tmp_path: Path):
    raw_dir = _write_mini_epm_raw(tmp_path)
    cfg = EnergiQConfig.load(Path("configs"))

    bundle = load_raw_tables(raw_dir, cfg.schema_mapping)
    assert bundle.ami.audit.has_power_quality is True
    assert bundle.billing is not None
    assert bundle.open_arrears is not None

    # Check AMI voltage & solar extraction
    feat_res = extract_ami_features(bundle.ami.frame)
    feats = {r["household_id"]: r for r in feat_res.household_features.iter_rows(named=True)}

    # H18 had 10 hours of 0V out of 100h, rest exact 240V -> deviation must be ~0.0% (NOT ~10%!)
    assert feats["H18"]["voltage_outage_hours"] == 10
    assert feats["H18"]["voltage_deviation_pct"] == pytest.approx(0.0, abs=0.01)
    # H01 bifasic (120+118)/2 = 119V vs 120V nominal -> 0.833% deviation
    assert feats["H01"]["voltage_deviation_pct"] == pytest.approx(0.833, abs=0.05)
    # H15 solar injection detected
    assert feats["H15"]["solar_export_kwh"] > 5.0
    assert feats["H15"]["solar_export_share"] > 0.1

    # Check billing normalization
    billing_df = bundle.billing.collect()
    # Cancelada bill for H01 must be removed (6 non-cancelled rows remain)
    assert billing_df.height == 6
    # Tripled Subsidios (-10,000 * 3) must deduplicate to exact 10,000.0
    h01_bills = billing_df.filter(pl.col("household_id") == "H01")
    assert h01_bills["subsidy_cop"].to_list() == [10000.0, 10000.0]
    # Unmatured 2026-09-15 bills must be flagged is_matured=False
    assert h01_bills.filter(pl.col("billing_period") == "2026-09-08")["is_matured"].item() is False
    assert h01_bills.filter(pl.col("billing_period") == "2026-08-13")["is_matured"].item() is True

    # Check open arrears join & tariff risk integration
    open_arrears = bundle.open_arrears.collect()
    risk_res = evaluate_supervised_tariff_risk(
        billing_df=billing_df,
        features_df=feat_res.household_features,
        open_arrears_df=open_arrears,
    )
    risks = {r["household_id"]: r for r in risk_res.scores.iter_rows(named=True)}
    assert risks["H15"]["days_overdue"] == 88
    assert risks["H15"]["open_arrears_count"] == 2
    assert risks["H15"]["reactive_surcharge_total_cop"] == pytest.approx(300000.0, abs=1.0)
    assert risks["H01"]["days_overdue"] == 0
    # Active open arrears must push H15 above H01 cleanly
    assert risks["H15"]["tariff_risk_score"] > risks["H01"]["tariff_risk_score"]
    assert "subsidy_share" in risk_res.scores.columns


def test_open_arrears_resolve_h02_vs_h04_and_h15_savings_alignment():
    from energiq.analytics.simulation import simulate_household_actions

    cfg = EnergiQConfig.load(Path("configs"))
    hh = pl.DataFrame(
        {
            "household_id": ["H02", "H04", "H15"],
            "coverage_status": ["sufficient", "sufficient", "sufficient"],
            "monthly_kwh": [103.0, 122.0, 97.0],
            "peak_share": [0.17, 0.21, 0.16],
            "load_factor": [0.42, 0.48, 0.45],
            "night_base_ratio": [0.55, 0.60, 0.50],
            "volatility_cv": [0.35, 0.40, 0.30],
            "anomaly_rate": [0.02, 0.03, 0.01],
            "ice_score": [58.0, 56.0, 52.0],
            "curva_punta": [60.0, 55.0, 58.0],
            "carga_base": [55.0, 52.0, 50.0],
            "calidad_electrica": [70.0, 72.0, 60.0],
            "segment": ["carga_base_elevada", "consumo_irregular", "consumo_irregular"],
            "bloque_diurno_pct": [35.0, 35.0, 38.0],
            "pico_nocturno_pct": [25.0, 25.0, 22.0],
            "current_bill_cop": [76198.92, 99766.74, 71408.73],
        }
    )
    billing = pl.DataFrame(
        {
            "household_id": ["H02", "H02", "H04", "H04", "H15", "H15"],
            "billing_period": [
                "2026-07-10",
                "2026-08-13",
                "2026-07-10",
                "2026-08-13",
                "2026-07-10",
                "2026-08-13",
            ],
            "bill_amount_cop": [66047.95, 91775.27, 45873.33, 103832.10, 88732.15, 71408.73],
            "subsidy_cop": [13034.62, 12825.73, 14600.86, 15258.94, 14588.73, 12601.54],
            "payment_status": ["en_mora", "en_mora", "al_dia", "al_dia", "en_mora", "en_mora"],
            "days_overdue": [18, 25, 0, 0, 59, 25],
            "is_matured": [True, True, True, True, True, True],
        }
    )
    open_arrears = pl.DataFrame(
        {
            "household_id": ["H02", "H15"],
            "open_arrears_count": [4, 14],
            "open_arrears_max_days": [180, 453],
        }
    )
    risk_res = evaluate_supervised_tariff_risk(
        billing_df=billing, features_df=hh, open_arrears_df=open_arrears
    )
    scores = {r["household_id"]: r for r in risk_res.scores.iter_rows(named=True)}
    assert scores["H02"]["tariff_risk_score"] > scores["H04"]["tariff_risk_score"]
    assert scores["H02"]["delinquency_probability"] > scores["H04"]["delinquency_probability"]

    # H15 recommendations vs simulate_household_actions must align on reconstructed bill
    enriched = hh.join(risk_res.scores, on="household_id", how="left")
    recs = generate_recommendations(enriched, cfg.offers)
    h15_recs = [r for r in recs.filter(pl.col("household_id") == "H15").iter_rows(named=True)]
    h15_row = enriched.filter(pl.col("household_id") == "H15").row(0, named=True)
    chosen = h15_recs[:2]
    sim = simulate_household_actions(h15_row, h15_recs, [r["offer_id"] for r in chosen])
    raw_kwh = sum(float(r["saving_kwh_month"]) for r in chosen)
    raw_cop = sum(float(r["saving_cop_month"]) for r in chosen)
    rem = 1.0
    for r in chosen:
        rem *= 1.0 - min(0.55, float(r["saving_kwh_month"]) / float(h15_row["monthly_kwh"]))
    comp_kwh = round(float(h15_row["monthly_kwh"]) * min(0.55, 1.0 - rem), 2)
    expected_cop = round(
        min(raw_cop * (comp_kwh / raw_kwh), float(h15_row["current_bill_cop"]) * 0.55), 2
    )
    assert sim["saving_cop_month"] <= raw_cop
    assert sim["saving_cop_month"] == pytest.approx(expected_cop, rel=1e-2)


def test_epm_6_plus_2_portfolio_prioritization_and_csv_export():
    cfg = EnergiQConfig.load(Path("configs"))
    hh = pl.DataFrame(
        {
            "household_id": ["H_PROSUMER", "H_SOLAR_OK", "H_MORA_HIGH"],
            "coverage_status": ["sufficient", "sufficient", "sufficient"],
            "monthly_kwh": [140.0, 210.0, 110.0],
            "ice_score": [48.0, 58.0, 42.0],
            "curva_punta": [45.0, 52.0, 48.0],
            "carga_base": [60.0, 62.0, 55.0],
            "calidad_electrica": [35.0, 75.0, 65.0],
            "segment": ["pico_nocturno", "eficiente_estable", "consumo_irregular"],
            "bloque_diurno_pct": [38.0, 42.0, 30.0],
            "pico_nocturno_pct": [26.0, 22.0, 25.0],
            "tariff_risk_level": ["alto", "bajo", "alto"],
            "delinquency_probability": [0.82, 0.12, 0.88],
            "days_overdue": [180, 0, 120],
            "mora_interest_months": [9, 0, 8],
            "reactive_intensity": [0.65, 0.15, 0.25],
            "reactive_surcharge_total_cop": [450000.0, 20000.0, 45000.0],
            "reactive_ex_kwh": [1200.0, 60.0, 90.0],
            "solar_export_share": [0.32, 0.0, 0.0],
            "solar_export_kwh": [917.6, 0.0, 0.0],
            "voltage_outage_hours": [154, 5, 10],
            "current_bill_cop": [85000.0, 165000.0, 92000.0],
        }
    )

    recs = generate_recommendations(hh, cfg.offers)
    for hid in ("H_PROSUMER", "H_SOLAR_OK", "H_MORA_HIGH"):
        sub = recs.filter(pl.col("household_id") == hid)
        assert 1 <= sub.height <= 3
        assert sub["priority_rank"].to_list() == list(range(1, sub.height + 1))

    prosumer_ids = set(recs.filter(pl.col("household_id") == "H_PROSUMER")["offer_id"].to_list())
    assert "SOLAR_BATERIAS" in prosumer_ids
    assert "SOLAR" not in prosumer_ids
    assert "PREPAGO" in prosumer_ids

    mora_ids = set(recs.filter(pl.col("household_id") == "H_MORA_HIGH")["offer_id"].to_list())
    assert "PREPAGO" in mora_ids
    assert "SOLAR" not in mora_ids

    csv_text = build_portfolio_csv_text(recs)
    assert "codigo_producto" in csv_text
    assert "origen_portafolio" in csv_text
    assert "SOLAR_BATERIAS" in csv_text


def test_export_portfolio_csv_endpoint_and_privacy_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    processed = tmp_path / "processed"
    processed.mkdir()
    outputs = tmp_path / "outputs"
    outputs.mkdir()

    (processed / "audit_metrics.json").write_text(
        json.dumps({"dataset_mode": "synthetic_demo"}), encoding="utf-8"
    )
    pl.DataFrame(
        {
            "household_id": ["H01"],
            "priority_rank": [1],
            "offer_id": ["EFICIENCIA"],
            "title": ["Eficiencia energética (diagnóstico energético profundo)"],
            "category": ["eficiencia"],
            "is_official_epm": [True],
            "description": ["Visita técnica"],
            "saving_kwh_month": [12.5],
            "saving_cop_month": [9625.0],
            "peak_reduction_kw": [0.05],
            "estimated_cost_cop": [120000],
            "rule_reason": ["ICE bajo muestra margen alto de ahorro."],
            "trigger_signal": ["eficiencia_integral"],
            "trigger_signal_label": ["Señal: Brecha de eficiencia (ICE)"],
            "projected_ice_delta": [4.5],
        }
    ).write_parquet(processed / "recommendations.parquet")
    pl.DataFrame({"household_id": ["H01"], "coverage_status": ["sufficient"]}).write_parquet(
        processed / "households_ice.parquet"
    )

    monkeypatch.setattr(settings, "DATA_PATH", processed)
    monkeypatch.setattr(settings, "OUTPUTS_PATH", outputs)
    monkeypatch.setattr(settings, "DATASET_MODE", "synthetic_demo")

    client = TestClient(app)
    res = client.get("/api/exports/portafolio.csv")
    assert res.status_code == 200
    assert "portafolio.csv" in res.headers.get("content-disposition", "")
    assert "EFICIENCIA" in res.text

    # Privacy guard: synthetic_demo server must reject epm_real artifacts with 403
    processed_real = tmp_path / "processed_real"
    processed_real.mkdir()
    (processed_real / "audit_metrics.json").write_text(
        json.dumps({"dataset_mode": "epm_real"}), encoding="utf-8"
    )
    pl.DataFrame({"household_id": ["H01"], "coverage_status": ["sufficient"]}).write_parquet(
        processed_real / "households_ice.parquet"
    )
    monkeypatch.setattr(settings, "DATA_PATH", processed_real)
    res_blocked = client.get("/api/exports/portafolio.csv")
    assert res_blocked.status_code == 403
