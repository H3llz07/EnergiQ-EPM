"""El Niño flexibility and tariff shock simulation router (Block B)."""

import polars as pl
from fastapi import APIRouter, Depends

from apps.api.config import settings
from apps.api.deps import get_config, get_store
from apps.api.schemas import ElNinoSimulateRequest, ElNinoSimulationResponse
from apps.api.store import ArtifactStore
from energiq.analytics.simulation import simulate_el_nino
from energiq.config import EnergiQConfig

router = APIRouter(tags=["el-nino"])


@router.post("/api/portfolio/el-nino/simulate", response_model=ElNinoSimulationResponse)
def simulate_el_nino_portfolio(
    payload: ElNinoSimulateRequest,
    store: ArtifactStore = Depends(get_store),
    cfg: EnergiQConfig = Depends(get_config),
) -> ElNinoSimulationResponse:
    dataset_mode = store.assert_dataset_mode_allowed(settings.DATASET_MODE)
    households = store.load_households_ice()
    payment_model = store.load_payment_model()

    hourly: pl.DataFrame | None = None
    try:
        hourly = store.load_hourly_profiles()
    except FileNotFoundError:
        hourly = None

    result = simulate_el_nino(
        households_df=households,
        hourly_profiles_df=hourly,
        params=payload.model_dump(),
        config=cfg.el_nino,
        payment_model=payment_model,
    )
    return ElNinoSimulationResponse(dataset_mode=dataset_mode, **result)
