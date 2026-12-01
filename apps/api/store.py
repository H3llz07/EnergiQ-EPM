"""Cached Polars-backed artifact reader with mtime invalidation and privacy enforcement."""

import functools
import json
from pathlib import Path
from typing import Any

import polars as pl

from apps.api.schemas import DatasetMode
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES


@functools.lru_cache(maxsize=32)
def _read_json_cached(path_str: str, mtime_ns: int) -> dict[str, Any]:
    del mtime_ns
    with Path(path_str).open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError(f"Expected JSON object in {path_str}")
    return data


@functools.lru_cache(maxsize=16)
def _read_parquet_cached(path_str: str, mtime_ns: int) -> pl.DataFrame:
    del mtime_ns
    return pl.read_parquet(path_str)


@functools.lru_cache(maxsize=8)
def _read_config_cached(config_dir_str: str, max_mtime_ns: int) -> EnergiQConfig:
    del max_mtime_ns
    return EnergiQConfig.load(Path(config_dir_str))


def load_cached_config(config_dir: Path) -> EnergiQConfig:
    """Load YAML configs with mtime-keyed cache invalidation."""
    yaml_files = sorted(config_dir.glob("*.yaml"))
    max_mtime = max((p.stat().st_mtime_ns for p in yaml_files), default=0)
    return _read_config_cached(str(config_dir.resolve()), max_mtime)


class ArtifactStore:
    """Read-only cached store over processed Parquet/JSON artifacts."""

    def __init__(self, data_path: Path) -> None:
        self.data_path = data_path

    def _require_file(self, key: str, label: str) -> Path:
        path = self.data_path / ARTIFACT_FILES[key]
        if not path.exists():
            raise FileNotFoundError(f"Missing processed {label}: {path}")
        return path

    def has_artifacts(self) -> bool:
        return (self.data_path / ARTIFACT_FILES["audit_metrics"]).exists() and (
            self.data_path / ARTIFACT_FILES["households_ice"]
        ).exists()

    def load_audit_metrics(self) -> dict[str, Any]:
        path = self._require_file("audit_metrics", "audit metrics")
        return _read_json_cached(str(path.resolve()), path.stat().st_mtime_ns)

    def assert_dataset_mode_allowed(self, configured_mode: str) -> DatasetMode:
        """Prevent accidental serving of real EPM data when locked to synthetic_demo."""
        audit = self.load_audit_metrics()
        artifact_mode = str(audit.get("dataset_mode", "synthetic_demo"))
        if configured_mode == "synthetic_demo" and artifact_mode == "epm_real":
            raise PermissionError(
                "Acceso bloqueado por privacidad: el servidor está configurado en modo "
                "'synthetic_demo' y no puede exponer artefactos 'epm_real'."
            )
        if artifact_mode not in ("synthetic_demo", "epm_real"):
            raise ValueError(f"Invalid dataset_mode in audit_metrics.json: {artifact_mode}")
        return artifact_mode  # type: ignore[return-value]

    def load_households_ice(self) -> pl.DataFrame:
        path = self._require_file("households_ice", "households artifact")
        return _read_parquet_cached(str(path.resolve()), path.stat().st_mtime_ns)

    def load_hourly_profiles(self) -> pl.DataFrame:
        path = self._require_file("hourly_profiles", "hourly profiles artifact")
        return _read_parquet_cached(str(path.resolve()), path.stat().st_mtime_ns)

    def load_recommendations(self) -> pl.DataFrame:
        path = self._require_file("recommendations", "recommendations artifact")
        return _read_parquet_cached(str(path.resolve()), path.stat().st_mtime_ns)

    def load_payment_model(self) -> dict[str, Any] | None:
        path = self.data_path / ARTIFACT_FILES["payment_model"]
        if not path.exists():
            return None
        return _read_json_cached(str(path.resolve()), path.stat().st_mtime_ns)

    def load_household_row(self, household_id: str) -> dict[str, Any] | None:
        path = self._require_file("households_ice", "households artifact")
        matched = pl.scan_parquet(path).filter(pl.col("household_id") == household_id).collect()
        if matched.is_empty():
            return None
        return matched.to_dicts()[0]

    def load_household_profile(self, household_id: str) -> pl.DataFrame:
        path = self._require_file("hourly_profiles", "hourly profiles artifact")
        return (
            pl.scan_parquet(path)
            .filter(pl.col("household_id") == household_id)
            .sort("hour")
            .collect()
        )

    def load_household_anomalies(self, household_id: str) -> list[dict[str, Any]]:
        path = self.data_path / ARTIFACT_FILES["anomaly_events"]
        if not path.exists():
            return []
        matched = (
            pl.scan_parquet(path)
            .filter(pl.col("household_id") == household_id)
            .sort("timestamp")
            .collect()
        )
        return matched.to_dicts()

    def load_household_recommendations(self, household_id: str) -> list[dict[str, Any]]:
        path = self._require_file("recommendations", "recommendations artifact")
        matched = pl.scan_parquet(path).filter(pl.col("household_id") == household_id).collect()
        return matched.to_dicts()
