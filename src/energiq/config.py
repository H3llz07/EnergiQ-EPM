"""Typed YAML configuration loader for EnergiQ."""

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, model_validator


class TableMapping(BaseModel):
    file_glob: str
    fallback_glob: str | list[str] | None = None
    columns: dict[str, str | list[str]]


class SchemaMappingConfig(BaseModel):
    ami: TableMapping
    billing: TableMapping
    customers: TableMapping
    notifications: TableMapping
    delinquency: TableMapping | None = None
    payment_links: TableMapping | None = None


class OfferItem(BaseModel):
    id: str
    title: str
    category: str
    description: str
    eligibility_rule: str
    saving_kwh_pct_min: float = Field(ge=0.0, le=1.0)
    saving_kwh_pct_max: float = Field(ge=0.0, le=1.0)
    peak_shift_pct: float = Field(ge=0.0, le=1.0)
    estimated_cost_cop: int = Field(ge=0)
    is_official_epm: bool = True

    @model_validator(mode="after")
    def validate_saving_bounds(self) -> "OfferItem":
        if self.saving_kwh_pct_min > self.saving_kwh_pct_max:
            raise ValueError(f"Offer {self.id}: saving_kwh_pct_min > saving_kwh_pct_max")
        return self


class OffersCatalogConfig(BaseModel):
    provisional: bool = True
    tariff_cop_per_kwh: float = Field(gt=0)
    offers: list[OfferItem]


class EndUseProxyCategory(BaseModel):
    key: str
    label: str
    driver_block: str
    min_pct: int = Field(ge=0, le=100)
    max_pct: int = Field(ge=0, le=100)

    @model_validator(mode="after")
    def validate_range(self) -> "EndUseProxyCategory":
        if self.min_pct > self.max_pct:
            raise ValueError(f"Proxy {self.key}: min_pct > max_pct")
        return self


class EndUseProxiesConfig(BaseModel):
    provisional: bool = True
    methodology_note: str
    categories: list[EndUseProxyCategory]


class ElNinoPreset(BaseModel):
    label: str
    adoption_rate: float = Field(gt=0.0, le=1.0)
    peak_shift_pct: float = Field(gt=0.0, le=1.0)
    tariff_increase_pct: float = Field(gt=0.0, le=1.0)


class ElNinoScenariosConfig(BaseModel):
    provisional: bool = True
    peak_hours: list[int]
    tariff_cop_per_kwh: float = Field(gt=0)
    horizon_months: int = Field(ge=1)
    cohort_scale_households: int = Field(ge=1)
    presets: dict[str, ElNinoPreset]


def _read_yaml(path: Path) -> dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        data = yaml.safe_load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected YAML mapping in {path}")
    return data


class EnergiQConfig(BaseModel):
    schema_mapping: SchemaMappingConfig
    offers: OffersCatalogConfig
    end_use_proxies: EndUseProxiesConfig
    el_nino: ElNinoScenariosConfig

    @classmethod
    def load(cls, config_dir: Path) -> "EnergiQConfig":
        return cls(
            schema_mapping=SchemaMappingConfig(**_read_yaml(config_dir / "schema_mapping.yaml")),
            offers=OffersCatalogConfig(**_read_yaml(config_dir / "offers_catalog.yaml")),
            end_use_proxies=EndUseProxiesConfig(**_read_yaml(config_dir / "end_use_proxies.yaml")),
            el_nino=ElNinoScenariosConfig(**_read_yaml(config_dir / "el_nino_scenarios.yaml")),
        )
