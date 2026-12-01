"""Environment-driven settings for the EnergiQ API."""

from pathlib import Path
from typing import Literal

from pydantic_settings import BaseSettings, SettingsConfigDict


class ApiSettings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    PROJECT_NAME: str = "EnergiQ API"
    VERSION: str = "0.1.0"
    DATA_PATH: Path = Path("data/processed")
    OUTPUTS_PATH: Path = Path("outputs")
    CONFIG_PATH: Path = Path("configs")
    DATASET_MODE: Literal["synthetic_demo", "epm_real"] = "synthetic_demo"
    ALLOWED_ORIGINS: list[str] = [
        "http://localhost:5173",
        "http://127.0.0.1:5173",
        "http://localhost:3000",
    ]


settings = ApiSettings()
