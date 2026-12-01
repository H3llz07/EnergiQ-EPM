"""FastAPI dependency providers for ArtifactStore and EnergiQConfig."""

from apps.api.config import settings
from apps.api.store import ArtifactStore, load_cached_config
from energiq.config import EnergiQConfig


def get_store() -> ArtifactStore:
    """Provide request-scoped ArtifactStore pointing to configured DATA_PATH."""
    return ArtifactStore(settings.DATA_PATH)


def get_config() -> EnergiQConfig:
    """Provide cached EnergiQConfig loaded from CONFIG_PATH."""
    return load_cached_config(settings.CONFIG_PATH)
