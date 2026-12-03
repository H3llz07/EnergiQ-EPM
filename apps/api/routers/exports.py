"""CSV export endpoints for mandatory EnergiQ deliverables (Block B)."""

import csv
import io
from collections.abc import Iterator
from typing import Any

import polars as pl
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse

from apps.api.config import settings
from apps.api.deps import get_config, get_store
from apps.api.routers.portfolio import (
    CregBandFilter,
    compute_filtered_campaign_payload,
)
from apps.api.schemas import RiskLevel
from apps.api.store import ArtifactStore
from energiq.analytics.campaigns import build_campaign_csv_text
from energiq.analytics.recommendations import build_portfolio_csv_text
from energiq.analytics.simulation import build_el_nino_scenarios_rows
from energiq.config import EnergiQConfig
from energiq.contracts import ARTIFACT_FILES, OUTPUT_FILES, sanitize_csv_text

router = APIRouter(tags=["exports"])

_CSV_RESPONSE_SPEC: dict[int | str, dict[str, Any]] = {200: {"content": {"text/csv": {}}}}


def _stream_utf8_bom_text(text: str) -> Iterator[bytes]:
    yield b"\xef\xbb\xbf"
    sanitized = sanitize_csv_text(text)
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


@router.get("/api/exports/campaign.csv", responses=_CSV_RESPONSE_SPEC)
def export_campaign_csv(
    segment: str | None = Query(default=None),
    min_ice: float | None = Query(default=None, ge=0, le=100),
    max_ice: float | None = Query(default=None, ge=0, le=100),
    risk_level: RiskLevel | None = Query(default=None),
    search: str | None = Query(default=None, max_length=120),
    zero_cost_only: bool = Query(default=False),
    creg_band: CregBandFilter | None = Query(default=None),
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> StreamingResponse:
    _, payload = compute_filtered_campaign_payload(
        store,
        cfg,
        segment=segment,
        min_ice=min_ice,
        max_ice=max_ice,
        risk_level=risk_level,
        search=search,
        zero_cost_only=zero_cost_only,
        creg_band=creg_band,
    )
    csv_text = build_campaign_csv_text(payload["items"])  # type: ignore[arg-type]
    return StreamingResponse(
        _stream_utf8_bom_text(csv_text),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="campana_notificaciones_app.csv"'},
    )
