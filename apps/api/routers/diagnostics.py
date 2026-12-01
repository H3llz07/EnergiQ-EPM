"""Diagnostics and dataset status router (Block A)."""

from fastapi import APIRouter, Depends

from apps.api.config import settings
from apps.api.deps import get_store
from apps.api.schemas import DataStatusResponse, HealthResponse
from apps.api.store import ArtifactStore

router = APIRouter(tags=["diagnostics"])


@router.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    return HealthResponse(status="ok", version=settings.VERSION)


@router.get("/api/diagnostics/data-status", response_model=DataStatusResponse)
def get_data_status(store: ArtifactStore = Depends(get_store)) -> DataStatusResponse:
    store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    metrics = store.load_audit_metrics()
    return DataStatusResponse(**metrics)
