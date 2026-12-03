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
uv run energiq generate-synthetic --output-dir data/raw/synthetic
uv run energiq audit --raw-dir data/raw/synthetic
uv run energiq run --raw-dir data/raw/synthetic --dataset-mode synthetic_demo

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
pnpm --dir apps/web run test
pnpm --dir apps/web run build

# Exportar notebook ejecutado + reporte HTML para jurados (en outputs/, gitignored)
uv run python scripts/export_jury_notebook.py
```

### Pruebas rápidas con cURL
```powershell
curl.exe -s http://127.0.0.1:8000/health
curl.exe -s http://127.0.0.1:8000/api/diagnostics/data-status
# En modo synthetic_demo: HH_0001 | En modo epm_real: H01
curl.exe -s http://127.0.0.1:8000/api/households/HH_0001
```

## 4. Ejecución con Docker (Local / WSL)

### Modo demo sintético (plug-and-play en clon limpio)
```powershell
wsl docker compose config -q
wsl docker compose up --build
```
- API disponible en `http://127.0.0.1:8000`
- Web SPA disponible en `http://127.0.0.1:8080`

### Modo real EPM (`epm_real`, local y sin subir datos crudos)
```powershell
# 1. Generar artefactos procesados localmente desde data/raw/epm/
uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real

# 2. Levantar contenedores leyendo los artefactos locales
$env:DATASET_MODE = "epm_real"
wsl docker compose up --build
```

## 5. Despliegue Demo Público (Vercel + Render) y Privacidad ([Sec. 13](Terminos_y_condiciones_Hackaton_2026.md))
- **Regla estricta:** `data/raw/`, `data/processed/` y `outputs/` están excluidos en `.gitignore`, y `data/raw/` también en `.dockerignore`. Los despliegues públicos en **Vercel** (`apps/web/vercel.json`) y **Render** (`render.yaml`, `healthCheckPath: /health`) operan **únicamente con `DATASET_MODE=synthetic_demo`** (`403 Forbidden` si se intenta exponer `epm_real`).
- Para el plan gratuito de Render, hacer *warm-up* previo de `GET /health` 1 minuto antes de demostrar la URL pública.

## 6. Flujo con Dataset Real EPM (`data/raw/epm/`)
1. Copiar los 5 archivos oficiales de `datos-reto.zip` dentro de `data/raw/epm/` (protegido por `.gitignore`).
2. Ejecutar `uv run energiq audit --raw-dir data/raw/epm` para revisar columnas, faltantes, rango temporal y cobertura.
3. Ajustar `configs/schema_mapping.yaml` si cambia algún encabezado (si hay anexos PDF, usar `uv run python scripts/extract_epm_pdf.py <pdf>`).
4. Ejecutar `uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real` y verificar que `DemoBanner` desaparezca en la UI.
5. Consultar `curl.exe -s http://127.0.0.1:8000/api/households/H01` o abrir `/hogar/H01` en la aplicación web.
