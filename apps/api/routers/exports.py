"""CSV export endpoints for mandatory EnergiQ deliverables (Block B)."""

import csv
import io
import re
from collections.abc import Iterator
from typing import Any

import polars as pl
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse

from apps.api.config import settings
from apps.api.deps import get_config, get_store
from apps.api.store import ArtifactStore
from energiq.analytics.recommendations import build_portfolio_csv_text
from energiq.analytics.simulation import build_el_nino_scenarios_rows
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES, OUTPUT_FILES

router = APIRouter(tags=["exports"])

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")
_PURE_NUMBER_RE = re.compile(r"^[+-]?\d+(?:\.\d+)?(?:[eE][+-]?\d+)?$")
_CSV_RESPONSE_SPEC: dict[int | str, dict[str, Any]] = {200: {"content": {"text/csv": {}}}}


def _sanitize_csv_cell(value: Any) -> Any:
    """Neutralize CSV formula injection on string cells without altering pure numbers."""
    if not isinstance(value, str) or not value:
        return value
    if value[0] in _FORMULA_PREFIXES and not _PURE_NUMBER_RE.match(value.strip()):
        return f"'{value}"
    return value


def _sanitize_csv_text(csv_text: str) -> str:
    """Apply formula-injection sanitization across every cell of serialized CSV text."""
    clean = csv_text.lstrip("\ufeff")
    if not clean:
        return ""
    reader = csv.reader(io.StringIO(clean))
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    for row in reader:
        writer.writerow([_sanitize_csv_cell(cell) for cell in row])
    return buf.getvalue()


def _stream_utf8_bom_text(text: str) -> Iterator[bytes]:
    yield b"\xef\xbb\xbf"
    sanitized = _sanitize_csv_text(text)
    chunk_size = 65_536
    for idx in range(0, len(sanitized), chunk_size):
        yield sanitized[idx : idx + chunk_size].encode("utf-8")


@router.get("/api/exports/ice-table.csv", responses=_CSV_RESPONSE_SPEC)
def export_ice_table_csv(store: ArtifactStore = Depends(get_store)) -> StreamingResponse:
    precomputed = settings.OUTPUTS_PATH / OUTPUT_FILES["ice_table"]
    audit_exists = (store.data_path / ARTIFACT_FILES["audit_metrics"]).exists()

    if store.has_artifacts() or audit_exists:
        store.assert_dataset_mode_allowed(settings.DATASET_MODE)
        df = store.load_households_ice()
        drop_cols = [c for c in ("end_use_layer2_json", "risk_drivers_json") if c in df.columns]
        csv_text = df.drop(drop_cols).write_csv()
    elif precomputed.exists() and settings.DATASET_MODE != "synthetic_demo":
        csv_text = precomputed.read_text(encoding="utf-8")
    else:
        raise HTTPException(
            status_code=503,
            detail="Artefactos de cartera no disponibles para exportar tabla ICE.",
        )

    return StreamingResponse(
        _stream_utf8_bom_text(csv_text),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{OUTPUT_FILES["ice_table"]}"'},
    )


@router.get("/api/exports/el-nino.csv", responses=_CSV_RESPONSE_SPEC)
def export_el_nino_csv(
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> StreamingResponse:
    try:
        store.assert_dataset_mode_allowed(settings.DATASET_MODE)
        households = store.load_households_ice()
    except FileNotFoundError as exc:
        precomputed = settings.OUTPUTS_PATH / OUTPUT_FILES["el_nino_scenarios"]
        if precomputed.exists() and settings.DATASET_MODE != "synthetic_demo":
            return StreamingResponse(
                _stream_utf8_bom_text(precomputed.read_text(encoding="utf-8")),
                media_type="text/csv; charset=utf-8",
                headers={
                    "Content-Disposition": (
                        f'attachment; filename="{OUTPUT_FILES["el_nino_scenarios"]}"'
                    )
                },
            )
        raise HTTPException(
            status_code=503,
            detail="Artefactos procesados no disponibles para exportar escenarios El Niño.",
        ) from exc

    hourly: pl.DataFrame | None = None
    try:
        hourly = store.load_hourly_profiles()
    except FileNotFoundError:
        hourly = None

    payment_model = store.load_payment_model()
    rows = build_el_nino_scenarios_rows(
        households_df=households,
        hourly_profiles_df=hourly,
        config=cfg.el_nino,
        payment_model=payment_model,
    )
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerows(rows)

    return StreamingResponse(
        _stream_utf8_bom_text(buf.getvalue()),
        media_type="text/csv; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="{OUTPUT_FILES["el_nino_scenarios"]}"'
        },
    )


@router.get("/api/exports/portafolio.csv", responses=_CSV_RESPONSE_SPEC)
def export_portfolio_csv(store: ArtifactStore = Depends(get_store)) -> StreamingResponse:
    precomputed = settings.OUTPUTS_PATH / OUTPUT_FILES["portfolio"]
    audit_exists = (store.data_path / ARTIFACT_FILES["audit_metrics"]).exists()

    if store.has_artifacts() or audit_exists:
        store.assert_dataset_mode_allowed(settings.DATASET_MODE)
        try:
            recs_df = store.load_recommendations()
        except FileNotFoundError as exc:
            raise HTTPException(
                status_code=503,
                detail="Artefacto de recomendaciones no disponible para exportar portafolio.",
            ) from exc
        csv_text = build_portfolio_csv_text(recs_df)
    elif precomputed.exists() and settings.DATASET_MODE != "synthetic_demo":
        csv_text = precomputed.read_text(encoding="utf-8")
    else:
        raise HTTPException(
            status_code=503,
            detail="Artefactos de cartera no disponibles para exportar portafolio.csv.",
        )

    return StreamingResponse(
        _stream_utf8_bom_text(csv_text),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{OUTPUT_FILES["portfolio"]}"'},
    )
