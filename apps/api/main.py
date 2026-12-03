"""Thin FastAPI application entrypoint, centralized error handlers, and OpenAPI surface."""

import json

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from apps.api.config import ApiSettings, settings
from apps.api.routers import diagnostics, el_nino, exports, households, portfolio
from apps.api.store import PrivacyModeError


def create_app(api_settings: ApiSettings | None = None) -> FastAPI:
    """Build and configure the FastAPI application instance."""
    cfg = api_settings or settings
    application = FastAPI(
        title=cfg.PROJECT_NAME,
        version=cfg.VERSION,
        description="API analitica local para perfilamiento AMI, ICE y El Nino (Grupo EPM).",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.ALLOWED_ORIGINS,
        allow_origin_regex=cfg.ALLOWED_ORIGIN_REGEX,
        allow_credentials=False,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    @application.exception_handler(FileNotFoundError)
    def handle_missing_artifacts(_request: Request, _exc: FileNotFoundError) -> JSONResponse:
        return JSONResponse(
            status_code=503,
            content={
                "detail": (
                    "Artefactos procesados no disponibles en data/processed/. "
                    "Ejecuta el pipeline de EnergiQ antes de consultar la API."
                )
            },
        )

    @application.exception_handler(PrivacyModeError)
    def handle_privacy_block(_request: Request, exc: PrivacyModeError) -> JSONResponse:
        return JSONResponse(status_code=403, content={"detail": str(exc)})

    @application.exception_handler(ValueError)
    def handle_invalid_artifact_value(_request: Request, _exc: ValueError) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "Error interno al procesar los artefactos analíticos."},
        )

    @application.exception_handler(json.JSONDecodeError)
    def handle_corrupt_json(_request: Request, _exc: json.JSONDecodeError) -> JSONResponse:
        return JSONResponse(
            status_code=500,
            content={"detail": "Artefacto JSON procesado corrupto o inválido."},
        )

    # Keep router registrations in alphabetical order to avoid merge collisions.
    application.include_router(diagnostics.router)
    application.include_router(el_nino.router)
    application.include_router(exports.router)
    application.include_router(households.router)
    application.include_router(portfolio.router)
    return application


app = create_app()
