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

- **Regla estricta:** `data/raw/`, `datos-reto/`, `data/processed/*.parquet|json` y `outputs/` están excluidos en `.gitignore` y `.dockerignore`. Ningún archivo crudo (`consumos.csv`, `facturas.csv`, `clientes.csv`, `dias_mora.csv`) se sube a GitHub ni a la nube.
- Con autorización de EPM, Render opera en `DATASET_MODE=epm_real` leyendo **exclusivamente artefactos procesados derivados** (~143 KB) desde un **Secret File** de Render (`/etc/secrets/epm_artifacts.tar.gz.b64`), manteniendo el repositorio público 100 % limpio. Si no se monta ese secreto, `synthetic_demo` sigue disponible cambiando `DATASET_MODE=synthetic_demo`.

- **URLs verificadas en vivo (evaluación EPM):**
  - **Web SPA (Vercel):** `https://energiq-epm.vercel.app/`
  - **API Swagger UI (Render):** `https://energiq-api.onrender.com/docs`
  - **Health / Data Status:** `https://energiq-api.onrender.com/health` · `https://energiq-api.onrender.com/api/diagnostics/data-status`

### Paso 1 — Empaquetar los artefactos procesados en local (sin datos crudos)
```powershell
uv run python scripts/export_render_secret.py
```
- Genera `outputs/entrega_epm/epm_artifacts.tar.gz.b64` (~131 KB, ignorado por Git).

### Paso 2 — Integrar en `main`
- Combinar los cambios en `main` mediante Pull Request y confirmar que el flujo de GitHub Actions (`CI`) finalice en verde.

### Paso 3 — Desplegar el Backend en Render (Free + Docker + Secret File)
1. En Render: **New → Blueprint** y seleccionar el repositorio `H3llz07/EnergiQ-EPM` en la rama `main` (lee automáticamente `render.yaml`).
2. En el servicio `energiq-api` → **Environment → Secret Files → Add Secret File**:
   - **Filename:** `epm_artifacts.tar.gz.b64` (Render lo monta en `/etc/secrets/epm_artifacts.tar.gz.b64`).
   - **Contents:** pegar el contenido de `outputs/entrega_epm/epm_artifacts.tar.gz.b64`.
3. Confirmar variables (`DATASET_MODE=epm_real`, `ARTIFACTS_SECRET_FILE=/etc/secrets/epm_artifacts.tar.gz.b64`, `ALLOWED_ORIGIN_REGEX=^https://energiq[a-z0-9-]*\.vercel\.app$`) y redesplegar si el Secret File se añadió después del primer build.
4. Verificar la URL pública (`https://energiq-api.onrender.com`):
```powershell
curl.exe -s https://energiq-api.onrender.com/health
curl.exe -s https://energiq-api.onrender.com/api/diagnostics/data-status
```
   Debe responder `"artifacts_ready": true` y `"dataset_mode": "epm_real"` (`total_households: 22`).

### Paso 4 — Desplegar el Frontend SPA en Vercel (Hobby)
1. En Vercel: **Add New → Project** e importar `H3llz07/EnergiQ-EPM` (rama `main`).
2. **Project Name:** usar un nombre que empiece por `energiq` (`energiq-epm`, publicado en `https://energiq-epm.vercel.app/`) para coincidir automáticamente con `ALLOWED_ORIGIN_REGEX` en producción y previews.
3. **Root Directory:** seleccionar `apps/web` (usará `apps/web/vercel.json` con `framework: null` y salida estática `build/client`).
4. **Environment Variables:** agregar `VITE_API_BASE_URL=https://energiq-api.onrender.com` (sin barra final) para **Production** y **Preview**.
5. Desplegar y verificar en ventana incógnito:
   - Que muestre los 22 hogares reales (`H01–H22`) sin el banner de datos sintéticos.
   - Recarga directa (`F5`) en `/epm`, `/epm/clientes`, `/epm/el-nino`, `/hogar/H01` y `/epm/auditoria` sin errores `404`.
   - Descarga funcional de CSV (ej. `/api/exports/ice-table.csv`) y cero errores CORS en DevTools.

### Paso 5 — Keep-Alive Externo para Evaluación (sin tocar el repositorio)
- El plan gratuito de Render hiberna tras ~15 min sin tráfico (el cliente web incluye reintentos automáticos y aviso de arranque de hasta 45 s). Para que los jurados entren con respuesta instantánea, crea un monitor HTTP gratuito en **UptimeRobot** o **cron-job.org** haciendo `GET https://energiq-api.onrender.com/health` cada **5 a 10 minutos** durante las jornadas de evaluación.

## 6. Flujo con Dataset Real EPM (`data/raw/epm/`)
1. Copiar los 5 archivos oficiales de `datos-reto.zip` dentro de `data/raw/epm/` (protegido por `.gitignore`).
2. Ejecutar `uv run energiq audit --raw-dir data/raw/epm` para revisar columnas, faltantes, rango temporal y cobertura.
3. Ajustar `configs/schema_mapping.yaml` si cambia algún encabezado (si hay anexos PDF, usar `uv run python scripts/extract_epm_pdf.py <pdf>`).
4. Ejecutar `uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real` y verificar que `DemoBanner` desaparezca en la UI.
5. Consultar `curl.exe -s http://127.0.0.1:8000/api/households/H01` o abrir `/hogar/H01` en la aplicación web.
