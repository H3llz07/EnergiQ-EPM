"""Cached Polars-backed artifact reader with mtime invalidation and privacy enforcement."""

import copy
import json
import threading
from pathlib import Path
from typing import Any

import polars as pl

from apps.api.schemas import DatasetMode
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES


class PrivacyModeError(PermissionError):
    """Raised when server privacy mode forbids serving epm_real artifacts."""


_CACHE_LOCK = threading.Lock()
_JSON_CACHE: dict[str, tuple[int, dict[str, Any]]] = {}
_PARQUET_CACHE: dict[str, tuple[int, pl.DataFrame]] = {}
_CONFIG_CACHE: dict[str, tuple[int, EnergiQConfig]] = {}
_INDEX_CACHE: dict[tuple[str, str], tuple[int, dict[str, Any]]] = {}


def _read_json_cached(path_str: str, mtime_ns: int) -> dict[str, Any]:
    with _CACHE_LOCK:
        cached = _JSON_CACHE.get(path_str)
        if cached is not None and cached[0] == mtime_ns:
            return copy.deepcopy(cached[1])
    with Path(path_str).open("r", encoding="utf-8") as fh:
        data = json.load(fh)
    if not isinstance(data, dict):
        raise ValueError("Expected JSON object in artifact")
    with _CACHE_LOCK:
        _JSON_CACHE[path_str] = (mtime_ns, data)
    return copy.deepcopy(data)


def _read_parquet_cached(path_str: str, mtime_ns: int) -> pl.DataFrame:
    with _CACHE_LOCK:
        cached = _PARQUET_CACHE.get(path_str)
        if cached is not None and cached[0] == mtime_ns:
            return cached[1]
    df = pl.read_parquet(path_str)
    with _CACHE_LOCK:
        _PARQUET_CACHE[path_str] = (mtime_ns, df)
    return df


def load_cached_config(config_dir: Path) -> EnergiQConfig:
    """Load YAML configs with mtime-keyed single-version cache invalidation."""
    yaml_files = sorted(config_dir.glob("*.yaml"))
    max_mtime = max((p.stat().st_mtime_ns for p in yaml_files), default=0)
    key = str(config_dir.resolve())
    with _CACHE_LOCK:
        cached = _CONFIG_CACHE.get(key)
        if cached is not None and cached[0] == max_mtime:
            return cached[1]
    cfg = EnergiQConfig.load(config_dir)
    with _CACHE_LOCK:
        _CONFIG_CACHE[key] = (max_mtime, cfg)
    return cfg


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
            raise PrivacyModeError(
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

    def get_households_mtime_ns(self) -> int:
        path = self.data_path / ARTIFACT_FILES["households_ice"]
        return path.stat().st_mtime_ns if path.exists() else 0

    def get_default_household_id(self) -> str | None:
        path = self.data_path / ARTIFACT_FILES["households_ice"]
        if not path.exists():
            return None
        df = self.load_households_ice()
        if df.is_empty():
            return None
        suff = df.filter(pl.col("coverage_status") == "sufficient").sort("household_id")
        if not suff.is_empty():
            return str(suff["household_id"][0])
        return str(df.sort("household_id")["household_id"][0])

    def _get_indexed_rows(
        self,
        key: str,
        label: str,
        sort_col: str | None = None,
    ) -> dict[str, list[dict[str, Any]]]:
        path = self._require_file(key, label)
        path_str = str(path.resolve())
        mtime_ns = path.stat().st_mtime_ns
        cache_key = (key, path_str)
        with _CACHE_LOCK:
            cached = _INDEX_CACHE.get(cache_key)
            if cached is not None and cached[0] == mtime_ns:
                return cached[1]
        df = _read_parquet_cached(path_str, mtime_ns)
        if sort_col and sort_col in df.columns:
            df = df.sort(sort_col)
        index: dict[str, list[dict[str, Any]]] = {}
        for row in df.iter_rows(named=True):
            hid = str(row["household_id"])
            index.setdefault(hid, []).append(row)
        with _CACHE_LOCK:
            _INDEX_CACHE[cache_key] = (mtime_ns, index)
        return index

    def load_household_row(self, household_id: str) -> dict[str, Any] | None:
        index = self._get_indexed_rows("households_ice", "households artifact")
        rows = index.get(household_id)
        if not rows:
            return None
        return dict(rows[0])

    def load_household_profile(self, household_id: str) -> pl.DataFrame:
        path = self._require_file("hourly_profiles", "hourly profiles artifact")
        path_str = str(path.resolve())
        mtime_ns = path.stat().st_mtime_ns
        cache_key = ("hourly_profiles_df", path_str)
        with _CACHE_LOCK:
            cached = _INDEX_CACHE.get(cache_key)
            if cached is not None and cached[0] == mtime_ns:
                by_id: dict[str, pl.DataFrame] = cached[1]
                empty_schema = by_id.get("__empty__")
                return by_id.get(
                    household_id, empty_schema if empty_schema is not None else pl.DataFrame()
                )
        df = _read_parquet_cached(path_str, mtime_ns).sort(["household_id", "hour"])
        parts = df.partition_by("household_id", as_dict=True, maintain_order=True)
        by_id = {str(k[0] if isinstance(k, tuple) else k): v for k, v in parts.items()}
        by_id["__empty__"] = df.head(0)
        with _CACHE_LOCK:
            _INDEX_CACHE[cache_key] = (mtime_ns, by_id)
        return by_id.get(household_id, by_id["__empty__"])

    def load_household_anomalies(self, household_id: str) -> list[dict[str, Any]]:
        path = self.data_path / ARTIFACT_FILES["anomaly_events"]
        if not path.exists():
            return []
        index = self._get_indexed_rows("anomaly_events", "anomaly events", sort_col="timestamp")
        return [dict(r) for r in index.get(household_id, [])]

    def load_household_recommendations(self, household_id: str) -> list[dict[str, Any]]:
        index = self._get_indexed_rows("recommendations", "recommendations artifact")
        return [dict(r) for r in index.get(household_id, [])]
