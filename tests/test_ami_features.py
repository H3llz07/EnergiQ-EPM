from datetime import datetime, timedelta

import polars as pl
import pytest

from energiq.features.ami_features import extract_ami_features


def _build_hourly_series(
    household_id: str,
    hours: int,
    scale: float = 1.0,
    spike_hour_index: int | None = None,
    with_quality: bool = True,
) -> list[dict[str, object]]:
    start = datetime(2026, 10, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    for idx in range(hours):
        ts = start + timedelta(hours=idx)
        hour = ts.hour
        if 0 <= hour <= 5:
            base = 0.25
        elif 18 <= hour <= 20:
            base = 1.40
        else:
            base = 0.65
        # Small deterministic day-to-day jitter so MAD > 0
        jitter = 0.02 * ((idx // 24) % 3 - 1)
        active = max(0.0, (base + jitter) * scale)
        if spike_hour_index is not None and idx == spike_hour_index:
            active = base * scale * 8.0
        row: dict[str, object] = {
            "household_id": household_id,
            "timestamp": ts,
            "active_kwh": active,
        }
        if with_quality:
            row["reactive_kwh"] = active * 0.20
            row["voltage_v"] = 120.0 + (0.5 if hour % 2 == 0 else -0.5)
            row["current_a"] = active * 8.0
        rows.append(row)
    return rows


def test_ami_features_size_invariance_and_normalized_curve() -> None:
    rows = _build_hourly_series("HH_BASE", 168, scale=1.0) + _build_hourly_series(
        "HH_DOUBLE", 168, scale=2.0
    )
    ami_df = pl.DataFrame(rows)

    result = extract_ami_features(ami_df.lazy(), peak_hours=[18, 19, 20])
    feats = result.household_features.sort("household_id")

    assert feats.height == 2
    assert feats["coverage_status"].to_list() == ["sufficient", "sufficient"]

    row_base = feats.filter(pl.col("household_id") == "HH_BASE").row(0, named=True)
    row_double = feats.filter(pl.col("household_id") == "HH_DOUBLE").row(0, named=True)

    assert row_double["monthly_kwh"] == pytest.approx(row_base["monthly_kwh"] * 2.0, rel=1e-6)
    assert row_double["peak_share"] == pytest.approx(row_base["peak_share"], rel=1e-6)
    assert row_double["personal_peak_share"] == pytest.approx(
        row_base["personal_peak_share"], rel=1e-6
    )
    assert row_double["daytime_share"] == pytest.approx(row_base["daytime_share"], rel=1e-6)
    assert row_double["load_factor"] == pytest.approx(row_base["load_factor"], rel=1e-6)
    assert row_double["night_base_ratio"] == pytest.approx(row_base["night_base_ratio"], rel=1e-6)
    assert row_double["volatility_cv"] == pytest.approx(row_base["volatility_cv"], rel=1e-6)
    assert row_base["power_factor_mean"] is not None
    assert row_base["voltage_deviation_pct"] is not None

    curve_base = result.hourly_profiles.filter(pl.col("household_id") == "HH_BASE")
    curve_double = result.hourly_profiles.filter(pl.col("household_id") == "HH_DOUBLE")
    assert curve_base.height == 24
    assert curve_base["normalized_share"].sum() == pytest.approx(1.0, abs=1e-6)
    assert curve_base.sort("hour")["normalized_share"].to_list() == pytest.approx(
        curve_double.sort("hour")["normalized_share"].to_list(), abs=1e-6
    )


def test_ami_features_edge_cases_under_72h_zero_kwh_and_mad_zero() -> None:
    short_rows = _build_hourly_series("HH_SHORT", 48, scale=1.0, with_quality=False)
    zero_rows = [
        {
            "household_id": "HH_ZERO",
            "timestamp": datetime(2026, 10, 1, 0, 0, 0) + timedelta(hours=i),
            "active_kwh": 0.0,
        }
        for i in range(120)
    ]
    flat_rows = [
        {
            "household_id": "HH_FLAT",
            "timestamp": datetime(2026, 10, 1, 0, 0, 0) + timedelta(hours=i),
            "active_kwh": 0.5,
        }
        for i in range(120)
    ]
    ami_df = pl.DataFrame(short_rows + zero_rows + flat_rows)

    result = extract_ami_features(ami_df.lazy(), peak_hours=[18, 19, 20])
    by_id = {r["household_id"]: r for r in result.household_features.iter_rows(named=True)}

    assert by_id["HH_SHORT"]["coverage_status"] == "insufficient"
    assert by_id["HH_ZERO"]["coverage_status"] == "insufficient"
    assert by_id["HH_ZERO"]["monthly_kwh"] == 0.0
    assert by_id["HH_ZERO"]["peak_share"] == 0.0
    assert by_id["HH_ZERO"]["load_factor"] == 0.0
    assert by_id["HH_ZERO"]["night_base_ratio"] == 0.0
    assert by_id["HH_FLAT"]["coverage_status"] == "sufficient"
    assert by_id["HH_FLAT"]["anomaly_count"] == 0
    assert by_id["HH_FLAT"]["power_factor_mean"] is None

    # No NaN or infinite values anywhere in numeric columns
    for col in ("monthly_kwh", "peak_share", "load_factor", "night_base_ratio", "volatility_cv"):
        assert result.household_features[col].is_nan().sum() == 0
        assert result.household_features[col].is_infinite().sum() == 0


def test_ami_features_detects_mad_anomaly_spike() -> None:
    # 10 days = 240 hours; inject spike on day 5 at hour 19 (idx = 5*24 + 19 = 139)
    rows = _build_hourly_series("HH_SPIKE", 240, scale=1.0, spike_hour_index=139)
    ami_df = pl.DataFrame(rows)

    result = extract_ami_features(ami_df.lazy(), peak_hours=[18, 19, 20])
    feat = result.household_features.row(0, named=True)

    assert feat["anomaly_count"] >= 1
    assert result.anomaly_events.height >= 1
    event = result.anomaly_events.sort("z_score", descending=True).row(0, named=True)
    assert event["household_id"] == "HH_SPIKE"
    assert event["hour"] == 19
    assert event["z_score"] > 3.5
    assert "pico" in event["reason"].lower() or "anómalo" in event["reason"].lower()

    hour_19_profile = result.hourly_profiles.filter(
        (pl.col("household_id") == "HH_SPIKE") & (pl.col("hour") == 19)
    ).row(0, named=True)
    # 1 single spike in 10 days (sum=1 < 3) must NOT flag the whole hour profile as anomalous
    assert hour_19_profile["is_anomaly"] is False


def test_ami_features_preserves_solar_export_and_impulse_signals() -> None:
    start = datetime(2026, 10, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    for idx in range(168):
        ts = start + timedelta(hours=idx)
        hour = ts.hour
        if 10 <= hour <= 14:
            # Net export back to the grid during sunny hours (negative active_kwh)
            active = -0.35
        elif 18 <= hour <= 20:
            active = 0.60
        else:
            active = 0.22
        if idx in (25, 73, 121):
            # Short high-power shower-like spikes
            active = 3.10
        rows.append(
            {
                "household_id": "HH_SOLAR",
                "timestamp": ts,
                "active_kwh": active,
                "reactive_kwh": 0.14 if 9 <= hour <= 17 else 0.04,
            }
        )

    result = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20])
    feat = result.household_features.row(0, named=True)

    assert feat["coverage_status"] == "sufficient"
    assert feat["solar_export_kwh"] > 0.0
    assert feat["solar_export_share"] > 0.0
    assert feat["short_spike_intensity"] > 0.0
    assert feat["reactive_intensity"] > 0.0
    assert (result.hourly_profiles["household_kwh"] >= 0.0).all()


def test_ami_features_recurrence_and_null_exclusion_and_until_cutoff() -> None:
    from energiq.features.ami_features import compute_ami_features_until

    start = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    # 30 days = 720h; inject 4 spikes at hour 19 (days 2, 5, 8, 12 -> 4/30 = 13.3% >= 5% & sum >= 3)
    for idx in range(720):
        ts = start + timedelta(hours=idx)
        day = idx // 24
        hour = ts.hour
        base = 0.25 if hour <= 5 else (1.40 if 18 <= hour <= 20 else 0.65)
        jitter = 0.02 * (day % 3 - 1)
        active: float | None = max(0.0, base + jitter)
        if hour == 19 and day in (2, 5, 8, 12):
            active = base * 8.0
        if idx in (10, 11):
            active = None  # missing telemetry must be excluded from hours_observed
        rows.append({"household_id": "HH_REC", "timestamp": ts, "active_kwh": active})

    ami_lf = pl.DataFrame(rows).lazy()
    res = extract_ami_features(ami_lf, peak_hours=[18, 19, 20])
    feat = res.household_features.row(0, named=True)
    assert feat["hours_observed"] == 718
    h19 = res.hourly_profiles.filter(pl.col("hour") == 19).row(0, named=True)
    assert h19["is_anomaly"] is True
    h10 = res.hourly_profiles.filter(pl.col("hour") == 10).row(0, named=True)
    assert h10["is_anomaly"] is False

    # compute_ami_features_until must strictly exclude timestamp >= cycle_date (zero leakage)
    cutoffs = pl.DataFrame(
        {
            "household_id": ["HH_REC", "HH_REC"],
            "cycle_date": [datetime(2026, 1, 10, 0, 0, 0), datetime(2026, 1, 20, 0, 0, 0)],
        }
    )
    until_df = compute_ami_features_until(ami_lf, cutoffs, peak_hours=[18, 19, 20]).sort(
        "cycle_date"
    )
    assert until_df.height == 2
    r0 = until_df.row(0, named=True)
    r1 = until_df.row(1, named=True)
    # 9 days * 24h - 2 null rows = 214 valid hours before 2026-01-10
    assert r0["hours_observed"] == 214
    assert r1["hours_observed"] == 19 * 24 - 2
    assert r0["anomaly_rate"] != r1["anomaly_rate"] or r0["monthly_kwh"] > 0.0

    # Synthetic billing_period format ("YYYY-MM") must expand to YYYY-MM-01 and parse cleanly
    ym_cutoffs = pl.DataFrame({"household_id": ["HH_REC"], "cycle_date": ["2026-02"]})
    ym_df = compute_ami_features_until(ami_lf, ym_cutoffs, peak_hours=[18, 19, 20])
    assert ym_df.height == 1
    assert ym_df.row(0, named=True)["hours_observed"] == 718
    assert ym_df.row(0, named=True)["peak_share"] > 0.0


def test_ami_features_filters_solar_cloud_noise_low_jitter_and_sorts_by_severity() -> None:
    start = datetime(2026, 5, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []

    # 30 days for a solar prosumer (net import = 0 on sunny middays, small import when cloudy)
    for idx in range(720):
        ts = start + timedelta(hours=idx)
        day = idx // 24
        hour = ts.hour
        if 10 <= hour <= 15:
            # 22 sunny days exporting (-0.25), 8 cloudy days importing 0.05..0.14 kW (not anomalous)
            active = -0.25 if day < 22 else 0.05 + 0.01 * (day - 22)
        elif 0 <= hour <= 5:
            active = 0.12
        elif 18 <= hour <= 20:
            active = 0.30
        else:
            active = 0.18

        # Inject 2 real severe spikes at hour 20 (different severities to verify ordering)
        if hour == 20 and day == 5:
            active = 1.60
        if hour == 20 and day == 12:
            active = 2.40
        # Inject 2 real outage drops to 0.00 kW at hour 3 (expected 0.12 kW)
        if hour == 3 and day in (7, 14):
            active = 0.0

        rows.append({"household_id": "HH_PROSUMER", "timestamp": ts, "active_kwh": active})

    # 30 days for a low-consumption non-solar home with routine +0.07 kW noise (must NOT trigger)
    for idx in range(720):
        ts = start + timedelta(hours=idx)
        day = idx // 24
        hour = ts.hour
        active = 0.08
        if hour == 11 and day in (3, 9, 15):
            active = 0.15  # +0.07 kW routine appliance (< 0.15 kW physical floor)
        rows.append({"household_id": "HH_LOW", "timestamp": ts, "active_kwh": active})

    res = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20])
    by_id = {r["household_id"]: r for r in res.household_features.iter_rows(named=True)}

    # Low-consumption routine jitter (+70 W) must produce zero anomalies
    assert by_id["HH_LOW"]["anomaly_count"] == 0

    # Solar prosumer must ignore cloudy midday 50..140 W imports, keeping only real spikes + drops
    prosumer_events = res.anomaly_events.filter(pl.col("household_id") == "HH_PROSUMER")
    assert prosumer_events.height == 4
    midday_false_positives = prosumer_events.filter(pl.col("hour").is_between(10, 15))
    assert midday_false_positives.height == 0

    # Events must be sorted by |z_score| descending (2.40 kW spike first, then 1.60 kW spike)
    abs_z = [abs(float(z)) for z in prosumer_events["z_score"].to_list()]
    assert abs_z == sorted(abs_z, reverse=True)
    assert prosumer_events.row(0, named=True)["observed_kwh"] == pytest.approx(2.4, abs=1e-3)
    drops = prosumer_events.filter(pl.col("observed_kwh") == 0.0)
    assert drops.height == 2


def test_ami_features_hourly_profile_marks_chronic_recurrence_at_five_percent() -> None:
    start = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    # 90 days = 2160 hours:
    # - Hour 14 has 6 severe spikes (6/90 = 6.67% >= 5% & sum=6 >= 5) -> True
    # - Hour 10 has 4 severe spikes (4/90 = 4.44% < 5% & sum=4 < 5) -> False
    for idx in range(90 * 24):
        ts = start + timedelta(hours=idx)
        day = idx // 24
        hour = ts.hour
        active = 0.20 + 0.01 * (day % 3 - 1)
        if hour == 14 and day in (5, 20, 35, 50, 65, 80):
            active = 2.50
        if hour == 10 and day in (10, 30, 50, 70):
            active = 2.50
        rows.append({"household_id": "HH_90D", "timestamp": ts, "active_kwh": active})

    res = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20, 21])
    prof = res.hourly_profiles
    h14 = prof.filter(pl.col("hour") == 14).row(0, named=True)
    h10 = prof.filter(pl.col("hour") == 10).row(0, named=True)
    assert h14["is_anomaly"] is True
    assert h10["is_anomaly"] is False


def test_ami_features_24h_spectrum_and_creg_101_120_bands() -> None:
    start = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    # 150 days (5 calendar months) across 3 households:
    # - HH_CREDIT: peak at hour 13 (tarde), months 1-4 = 10 kWh/day, last 30d = 7.5 kWh/day
    # - HH_NEUTRAL: peak at hour 19 (punta_sin), steady 10 kWh/day (~100% -> neutral_90_110)
    # - HH_SURCHARGE: peak at hour 23 (noche_tardia, wrap {22,23,0}), last 30d = 13 kWh/day
    for day in range(150):
        recent = day >= 120
        for hour in range(24):
            ts = start + timedelta(days=day, hours=hour)
            # HH_CREDIT (total/day = 10.0 baseline, 7.5 recent)
            c_base = 2.0 if hour == 13 else (10.0 - 2.0) / 23.0
            rows.append(
                {
                    "household_id": "HH_CREDIT",
                    "timestamp": ts,
                    "active_kwh": c_base * (0.75 if recent else 1.0),
                }
            )
            # HH_NEUTRAL (total/day = 10.0 steady)
            n_base = 2.0 if hour == 19 else (10.0 - 2.0) / 23.0
            rows.append({"household_id": "HH_NEUTRAL", "timestamp": ts, "active_kwh": n_base})
            # HH_SURCHARGE (total/day = 10.0 baseline, 13.0 recent; peak at 23, wrap 22 & 0)
            if hour == 23:
                s_base = 2.5
            elif hour in (22, 0):
                s_base = 1.25
            else:
                s_base = (10.0 - 5.0) / 21.0
            rows.append(
                {
                    "household_id": "HH_SURCHARGE",
                    "timestamp": ts,
                    "active_kwh": s_base * (1.30 if recent else 1.0),
                }
            )

    billing_df = pl.DataFrame(
        {
            "household_id": ["HH_CREDIT", "HH_NEUTRAL", "HH_SURCHARGE"],
            "subsidy_cop": [15000.0, 12000.0, 0.0],
        }
    )
    res = extract_ami_features(
        pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20], billing_df=billing_df
    )
    by_id = {r["household_id"]: r for r in res.household_features.iter_rows(named=True)}

    credit = by_id["HH_CREDIT"]
    assert credit["personal_peak_hour"] == 13
    assert credit["peak_regime"] == "tarde"
    assert credit["daytime_share"] > 0.50
    assert credit["creg_band"] == "credito_lt_90"
    assert credit["creg_ratio_pct"] == pytest.approx(75.0, abs=1.0)
    assert credit["creg_excess_kwh_month"] == 0.0
    assert credit["creg_surcharge_factor"] == pytest.approx(1.30)

    neutral = by_id["HH_NEUTRAL"]
    assert neutral["personal_peak_hour"] == 19
    assert neutral["peak_regime"] == "punta_sin"
    assert neutral["creg_band"] == "neutral_90_110"
    assert neutral["creg_ratio_pct"] == pytest.approx(100.0, abs=1.0)
    assert neutral["creg_excess_kwh_month"] == 0.0
    assert neutral["creg_surcharge_factor"] == pytest.approx(1.30)

    surcharge = by_id["HH_SURCHARGE"]
    assert surcharge["personal_peak_hour"] == 23
    assert surcharge["peak_regime"] == "noche_tardia"
    # Circular 3h window {22, 23, 0} holds 5.0 / 10.0 = 0.50 of daily energy
    assert surcharge["personal_peak_share"] == pytest.approx(0.50, abs=0.02)
    assert surcharge["creg_band"] == "recargo_gt_110"
    assert surcharge["creg_ratio_pct"] == pytest.approx(130.0, abs=1.0)
    assert surcharge["creg_excess_kwh_month"] > 50.0
    assert surcharge["creg_surcharge_factor"] == pytest.approx(1.50)


def test_ami_features_caps_chronic_hours_at_four_and_uses_bidirectional_prosumer_pf() -> None:
    start = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    # HH_MANY_ANOM: 70 days with 7 spikes (>=10%) in 6 distinct hours -> capped at 4 hours
    # HH_PROSUMER_BI: 30 days with 0.20 kWh import + 0.80 export -> bidirectional PF >= 0.70
    for day in range(70):
        for hour in range(24):
            ts = start + timedelta(days=day, hours=hour)
            val = 0.25 + 0.01 * (day % 3 - 1)
            if hour in (6, 8, 10, 14, 18, 20) and day < 7:
                val = 2.8
            rows.append(
                {
                    "household_id": "HH_MANY_ANOM",
                    "timestamp": ts,
                    "active_kwh": val,
                    "reactive_kwh": 0.05,
                    "export_kwh": 0.0,
                }
            )
            if day < 30:
                rows.append(
                    {
                        "household_id": "HH_PROSUMER_BI",
                        "timestamp": ts,
                        "active_kwh": 0.20,
                        "reactive_kwh": 0.35,
                        "export_kwh": 0.80 if 9 <= hour <= 15 else 0.0,
                    }
                )

    res = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20, 21])
    anom_prof = res.hourly_profiles.filter(
        (pl.col("household_id") == "HH_MANY_ANOM") & pl.col("is_anomaly")
    )
    assert anom_prof.height <= 4

    by_id = {r["household_id"]: r for r in res.household_features.iter_rows(named=True)}
    prosumer = by_id["HH_PROSUMER_BI"]
    assert prosumer["solar_export_share"] > 0.05
    # Pure import PF would be ~0.496 every hour; 7h midday solar export raises mean PF to ~0.627
    assert prosumer["power_factor_mean"] > 0.60


def test_ami_features_creg_excludes_partial_days_and_guards_vacancy() -> None:
    start = datetime(2026, 1, 1, 0, 0, 0)
    rows: list[dict[str, object]] = []
    # 150 days: 120d baseline (10 kWh/day) + 3h partial day.
    # HH_VACANT drops below 20% in the last 30 days -> must be baja_ocupacion, not credito_lt_90
    for day in range(150):
        recent = day >= 120
        for hour in range(24):
            if day == 119 and hour >= 3:
                continue  # partial day (<20h) must be excluded from CREG daily average
            ts = start + timedelta(days=day, hours=hour)
            rows.append(
                {
                    "household_id": "HH_VACANT",
                    "timestamp": ts,
                    "active_kwh": (1.0 / 24.0) if recent else (10.0 / 24.0),
                }
            )
            rows.append(
                {
                    "household_id": "HH_STEADY_PARTIAL",
                    "timestamp": ts,
                    "active_kwh": 10.0 / 24.0,
                }
            )

    res = extract_ami_features(pl.DataFrame(rows).lazy(), peak_hours=[18, 19, 20, 21])
    by_id = {r["household_id"]: r for r in res.household_features.iter_rows(named=True)}
    assert by_id["HH_VACANT"]["creg_band"] == "baja_ocupacion"
    assert by_id["HH_STEADY_PARTIAL"]["creg_band"] == "neutral_90_110"
    assert by_id["HH_STEADY_PARTIAL"]["creg_ratio_pct"] == pytest.approx(100.0, abs=1.0)
