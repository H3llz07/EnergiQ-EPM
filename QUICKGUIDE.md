# EnergiQ — Guía Rápida de Arranque, Docker y Despliegue

Plataforma local de inteligencia del comportamiento energético (**Hackatón Innóvate Grupo EPM 2026**).

## 1. Requisitos Locales
- Python `3.12` gestionado con `uv` (`>= 0.12`)
- Node.js `>= 22.22` + `pnpm`
- Docker + Docker Compose (en Windows vía WSL: `wsl docker compose`)

## 2. Arranque Local Completo (Datos Sintéticos Demo)

```powershell
# 1. Instalar dependencias Python y Frontend
uv sync --python 3.12
pnpm --dir apps/web install --frozen-lockfile

# 2. Generar datos sintéticos, auditar calidad y ejecutar pipeline completo
uv run energiq generate-synthetic
uv run energiq audit
uv run energiq run --dataset-mode synthetic_demo

# 3. Levantar API FastAPI (Terminal 1)
uv run uvicorn apps.api.main:app --reload --port 8000

# 4. Levantar Frontend React Router v8 (Terminal 2)
pnpm --dir apps/web run dev
```

## 3. Verificaciones Automatizadas y Notebook
```powershell
node --test .agents/hooks/repo-rules.test.mjs
uv run pytest -v
uv run ruff check src apps tests scripts
uv run python scripts/export_openapi.py
node scripts/check_openapi_drift.mjs
pnpm --dir apps/web run typecheck
pnpm --dir apps/web run build
uv run jupyter nbconvert --to notebook --execute notebooks/energiq_reproducible.ipynb --output "$env:TEMP\energiq_executed.ipynb"
```

### Pruebas rápidas con cURL
```powershell
curl.exe -s http://127.0.0.1:8000/health
curl.exe -s http://127.0.0.1:8000/api/diagnostics/data-status
curl.exe -s http://127.0.0.1:8000/api/households/HH_0001
```

## 4. Ejecución con Docker (Local / WSL)
```powershell
wsl docker compose config -q
wsl docker compose up --build
```
- API disponible en `http://127.0.0.1:8000`
- Web SPA disponible en `http://127.0.0.1:8080`

## 5. Despliegue Demo Público (Vercel + Render) y Privacidad ([Sec. 13](Terminos_y_condiciones_Hackaton_2026.md))
- **Regla estricta:** `data/raw/` está excluido en `.gitignore` y `.dockerignore`. Los despliegues públicos en **Vercel** (`apps/web/vercel.json`) y **Render** (`render.yaml`, `healthCheckPath: /health`) operan **únicamente con `DATASET_MODE=synthetic_demo`** salvo autorización escrita expresa de EPM.
- Para el plan gratuito de Render, hacer *warm-up* previo de `GET /health` 1 minuto antes de demostrar la URL pública.

## 6. Protocolo del Martes 1 de Diciembre (Dataset Real EPM)
1. Copiar archivos reales de EPM dentro de `data/raw/` (protegido por `.gitignore`).
2. Ejecutar `uv run energiq audit` para revisar columnas, faltantes, rango temporal y cobertura.
3. Ajustar `configs/schema_mapping.yaml` (si hay anexos PDF, usar `uv run python scripts/extract_epm_pdf.py <pdf>`).
4. Ejecutar `uv run energiq run --dataset-mode epm_real` y verificar que `DemoBanner` desaparezca en la UI.
