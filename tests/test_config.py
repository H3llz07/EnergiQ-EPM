from pathlib import Path

from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES, CANONICAL_AMI_COLS, CANONICAL_BILLING_COLS


def test_load_yaml_configs_and_validate_ranges():
    cfg = EnergiQConfig.load(Path("configs"))

    assert cfg.el_nino.peak_hours == [18, 19, 20, 21]
    assert cfg.el_nino.tariff_cop_per_kwh > 0
    assert cfg.el_nino.cohort_scale_households > 0

    for preset in cfg.el_nino.presets.values():
        assert 0 < preset.adoption_rate <= 1.0
        assert 0 < preset.peak_shift_pct <= 1.0
        assert 0 < preset.tariff_increase_pct <= 1.0

    assert len(cfg.offers.offers) >= 5
    for offer in cfg.offers.offers:
        assert 0 <= offer.saving_kwh_pct_min <= offer.saving_kwh_pct_max <= 1.0
        assert 0 <= offer.peak_shift_pct <= 1.0

    for proxy in cfg.end_use_proxies.categories:
        assert 0 <= proxy.min_pct <= proxy.max_pct <= 100

    assert "household_id" in CANONICAL_AMI_COLS
    assert "active_kwh" in CANONICAL_AMI_COLS
    assert "bill_amount_cop" in CANONICAL_BILLING_COLS
    assert "households_ice" in ARTIFACT_FILES
