"""Deterministic synthetic dataset generator mimicking EPM AMI, billing, and customer tables."""

import json
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import polars as pl

ARCHETYPE_WEIGHTS = (
    ("eficiente_estable", 0.30),
    ("pico_nocturno", 0.30),
    ("carga_base_elevada", 0.22),
    ("consumo_irregular", 0.18),
)

MUNICIPALITIES = ("Medellín", "Envigado", "Bello", "Itagüí", "Sabaneta", "Rionegro")


def _base_24h_curve(archetype: str) -> np.ndarray:
    hours = np.arange(24, dtype=np.float64)
    if archetype == "eficiente_estable":
        curve = (
            0.16
            + 0.10 * np.exp(-0.5 * ((hours - 7.5) / 2.0) ** 2)
            + 0.18 * np.exp(-0.5 * ((hours - 13.0) / 2.5) ** 2)
            + 0.22 * np.exp(-0.5 * ((hours - 19.5) / 2.0) ** 2)
        )
    elif archetype == "pico_nocturno":
        curve = (
            0.14
            + 0.08 * np.exp(-0.5 * ((hours - 8.0) / 2.0) ** 2)
            + 0.12 * np.exp(-0.5 * ((hours - 13.0) / 2.0) ** 2)
            + 0.68 * np.exp(-0.5 * ((hours - 19.2) / 1.4) ** 2)
        )
    elif archetype == "carga_base_elevada":
        curve = (
            0.34
            + 0.06 * np.exp(-0.5 * ((hours - 12.5) / 3.0) ** 2)
            + 0.14 * np.exp(-0.5 * ((hours - 20.0) / 2.2) ** 2)
        )
    else:  # consumo_irregular
        curve = (
            0.18
            + 0.18 * np.exp(-0.5 * ((hours - 10.0) / 2.5) ** 2)
            + 0.32 * np.exp(-0.5 * ((hours - 20.5) / 2.2) ** 2)
        )
    return curve


def generate_synthetic_dataset(
    output_dir: Path,
    n_households: int = 120,
    days: int = 60,
    seed: int = 42,
) -> dict[str, Any]:
    """Generate deterministic synthetic AMI, billing, customer, and notification CSV files."""
    if n_households < 4:
        raise ValueError("n_households must be >= 4 to include edge-case households.")
    if days < 4:
        raise ValueError("days must be >= 4 to provide sufficient hourly coverage.")

    output_dir.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(seed)

    total_hours = days * 24
    start_dt = datetime(2026, 9, 1, 0, 0, 0)
    timestamps = [start_dt + timedelta(hours=h) for h in range(total_hours)]
    hours_of_day = np.array([dt.hour for dt in timestamps], dtype=np.int32)
    is_weekend = np.array([dt.weekday() >= 5 for dt in timestamps], dtype=bool)

    household_ids = [f"HH_{i:04d}" for i in range(1, n_households + 1)]
    under_72h_ids = household_ids[-3:-1]
    zero_kwh_ids = [household_ids[-1]]

    archetype_names = [a for a, _ in ARCHETYPE_WEIGHTS]
    archetype_probs = [p for _, p in ARCHETYPE_WEIGHTS]

    ami_frames: list[pl.DataFrame] = []
    billing_rows: list[dict[str, Any]] = []
    customer_rows: list[dict[str, Any]] = []
    notif_rows: list[dict[str, Any]] = []

    for idx, hh_id in enumerate(household_ids):
        stratum = int(rng.choice([1, 2, 3, 4, 5, 6], p=[0.12, 0.28, 0.32, 0.16, 0.08, 0.04]))
        municipality = str(MUNICIPALITIES[idx % len(MUNICIPALITIES)])
        customer_rows.append(
            {
                "household_id": hh_id,
                "stratum": stratum,
                "municipality": municipality,
            }
        )

        if hh_id in zero_kwh_ids:
            hh_timestamps = timestamps
            active = np.zeros(total_hours, dtype=np.float64)
            reactive = np.zeros(total_hours, dtype=np.float64)
            voltage = np.full(total_hours, 120.0, dtype=np.float64)
            current = np.zeros(total_hours, dtype=np.float64)
            archetype = "zero_kwh"
        else:
            archetype = str(rng.choice(archetype_names, p=archetype_probs))
            hh_hours = 48 if hh_id in under_72h_ids else total_hours
            hh_timestamps = timestamps[:hh_hours]
            hh_hod = hours_of_day[:hh_hours]
            hh_wknd = is_weekend[:hh_hours]

            scale = float(rng.uniform(0.65, 1.85))
            curve = _base_24h_curve(archetype)[hh_hod] * scale
            curve = np.where(hh_wknd, curve * float(rng.uniform(1.02, 1.15)), curve)

            noise_std = 0.24 if archetype == "consumo_irregular" else 0.08
            noise = rng.normal(1.0, noise_std, size=hh_hours)
            active = np.clip(curve * noise, 0.02, None)

            if archetype == "consumo_irregular":
                spike_mask = rng.random(hh_hours) < 0.02
                active = np.where(spike_mask, active * rng.uniform(3.2, 4.8, size=hh_hours), active)

            # ~8% of regular synthetic homes export midday solar surplus (10:00-14:00)
            if hh_id not in under_72h_ids and idx % 12 == 5:
                sun_mask = (hh_hod >= 10) & (hh_hod <= 14)
                active = np.where(sun_mask, -rng.uniform(0.08, 0.28, size=hh_hours), active)

            pf_mean = {
                "eficiente_estable": 0.96,
                "pico_nocturno": 0.91,
                "carga_base_elevada": 0.93,
                "consumo_irregular": 0.84,
            }[archetype]
            pf = np.clip(rng.normal(pf_mean, 0.025, size=hh_hours), 0.72, 0.995)
            reactive = np.abs(active) * np.tan(np.arccos(pf))

            v_std = 3.2 if archetype == "consumo_irregular" else 1.1
            voltage = np.round(rng.normal(120.0, v_std, size=hh_hours), 2)
            current = np.round((np.abs(active) * 1000.0) / np.maximum(voltage * pf, 1.0), 3)

        ami_frames.append(
            pl.DataFrame(
                {
                    "household_id": [hh_id] * len(hh_timestamps),
                    "timestamp": [dt.strftime("%Y-%m-%dT%H:%M:%S") for dt in hh_timestamps],
                    "active_kwh": np.round(active, 4),
                    "reactive_kwh": np.round(reactive, 4),
                    "voltage_v": voltage,
                    "current_a": current,
                }
            )
        )

        # Billing rows (2 months) with non-circular probabilistic transition from t-1 -> t
        mean_monthly_kwh = (
            float(np.mean(np.maximum(active, 0.0)) * 720.0) if active.size > 0 else 0.0
        )
        base_tariff = 890.0
        subsidy_rate = {1: 0.50, 2: 0.40, 3: 0.15}.get(stratum, 0.0)
        base_risk_propensity = (
            (0.65 if archetype == "consumo_irregular" else 0.10)
            + (0.28 if stratum <= 2 else 0.0)
            + (0.12 if archetype == "pico_nocturno" else 0.0)
        )
        prior_days = 0
        for m_idx, period in enumerate(("2026-09", "2026-10")):
            month_kwh = mean_monthly_kwh * (1.0 + (0.04 if m_idx == 1 else -0.02))
            gross_bill = month_kwh * base_tariff
            subsidy = gross_bill * min(subsidy_rate, 1.0) * 0.65
            net_bill = max(0.0, gross_bill - subsidy)
            if m_idx == 0:
                is_mora_m0 = bool(rng.random() < min(0.92, base_risk_propensity))
                days_overdue = (
                    int(rng.integers(7, 30)) if is_mora_m0 else int(rng.choice([0, 0, 0, 2]))
                )
                prior_days = days_overdue
            else:
                # Period 2 mora is driven probabilistically by t-1 overdue + tariff burden + load
                p_mora_m1 = min(
                    0.94,
                    0.06
                    + (0.48 if prior_days > 5 else 0.0)
                    + (0.22 if archetype == "consumo_irregular" else 0.0)
                    + (0.14 if stratum <= 2 and net_bill > 140_000 else 0.0),
                )
                is_mora_m1 = bool(rng.random() < p_mora_m1)
                days_overdue = (
                    int(rng.integers(8, 35)) if is_mora_m1 else int(rng.choice([0, 0, 0, 3]))
                )
            payment_status = "en_mora" if days_overdue > 5 else "al_dia"
            billing_rows.append(
                {
                    "household_id": hh_id,
                    "billing_period": period,
                    "bill_amount_cop": round(net_bill, 2),
                    "tariff_code": f"RES_E{stratum}",
                    "subsidy_cop": round(subsidy, 2),
                    "payment_status": payment_status,
                    "days_overdue": days_overdue,
                }
            )

        n_notifs = min(
            4,
            (2 if archetype == "pico_nocturno" else 1 if archetype == "consumo_irregular" else 0)
            + (2 if prior_days > 5 else 0)
            + (1 if rng.random() < 0.35 else 0),
        )
        for k in range(n_notifs):
            notif_rows.append(
                {
                    "household_id": hh_id,
                    "sent_at": f"2026-10-{10 + k:02d}T18:30:00",
                    "channel": "app_epm",
                    "message_type": (
                        "alerta_mora"
                        if prior_days > 5
                        else ("alerta_punta" if archetype == "pico_nocturno" else "resumen_mensual")
                    ),
                }
            )

    ami_df = pl.concat(ami_frames, how="vertical")
    billing_df = pl.DataFrame(billing_rows)
    customers_df = pl.DataFrame(customer_rows)
    notif_df = pl.DataFrame(notif_rows)

    ami_path = output_dir / "ami_sintetico.csv"
    billing_path = output_dir / "facturas_sinteticas.csv"
    customers_path = output_dir / "clientes_sinteticos.csv"
    notif_path = output_dir / "notificaciones_sinteticas.csv"

    ami_df.write_csv(ami_path)
    billing_df.write_csv(billing_path)
    customers_df.write_csv(customers_path)
    notif_df.write_csv(notif_path)

    metadata = {
        "dataset_mode": "synthetic_demo",
        "seed": seed,
        "n_households": n_households,
        "days": days,
        "ami_rows": ami_df.height,
        "edge_case_households": {
            "under_72h": under_72h_ids,
            "zero_kwh": zero_kwh_ids,
        },
        "files": [ami_path.name, billing_path.name, customers_path.name, notif_path.name],
    }
    (output_dir / "synthetic_metadata.json").write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return metadata
