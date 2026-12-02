"""Diagnostics and dataset status router (Block A)."""

from fastapi import APIRouter, Depends

from apps.api.config import settings
from apps.api.deps import get_store
from apps.api.schemas import DataStatusResponse, HealthResponse
from apps.api.store import ArtifactStore

router = APIRouter(tags=["diagnostics"])


@router.get("/health", response_model=HealthResponse)
def health_check(store: ArtifactStore = Depends(get_store)) -> HealthResponse:
    return HealthResponse(
        status="ok",
        version=settings.VERSION,
        artifacts_ready=store.has_artifacts(),
    )


@router.get("/api/diagnostics/data-status", response_model=DataStatusResponse)
def get_data_status(store: ArtifactStore = Depends(get_store)) -> DataStatusResponse:
    store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    metrics = store.load_audit_metrics()
    default_hid = metrics.get("default_household_id") or store.get_default_household_id()
    active_k = int(metrics.get("active_k") or 0) or len(metrics.get("silhouette_rows", []))
    return DataStatusResponse(
        **{
            **metrics,
            "default_household_id": default_hid,
            "active_k": active_k,
        }
    )
