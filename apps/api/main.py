"""Thin FastAPI application entrypoint, centralized error handlers, and OpenAPI surface."""

import json

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from apps.api.config import settings
from apps.api.routers import diagnostics, el_nino, exports, households, portfolio
from apps.api.store import PrivacyModeError

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="API analitica local para perfilamiento AMI, ICE y El Nino (Grupo EPM).",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.ALLOWED_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "OPTIONS"],
    allow_headers=["Content-Type", "Accept"],
)


@app.exception_handler(FileNotFoundError)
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


@app.exception_handler(PrivacyModeError)
def handle_privacy_block(_request: Request, exc: PrivacyModeError) -> JSONResponse:
    return JSONResponse(status_code=403, content={"detail": str(exc)})


@app.exception_handler(ValueError)
def handle_invalid_artifact_value(_request: Request, _exc: ValueError) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "Error interno al procesar los artefactos analíticos."},
    )


@app.exception_handler(json.JSONDecodeError)
def handle_corrupt_json(_request: Request, _exc: json.JSONDecodeError) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "Artefacto JSON procesado corrupto o inválido."},
    )


# Keep router registrations in alphabetical order to avoid merge collisions.
app.include_router(diagnostics.router)
app.include_router(el_nino.router)
app.include_router(exports.router)
app.include_router(households.router)
app.include_router(portfolio.router)
