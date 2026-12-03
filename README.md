# EnergiQ — Inteligencia del Comportamiento Energético Residencial (EPM)

Plataforma analítica reproducible y aplicación web para convertir telemetría AMI horaria y facturación residencial en decisiones accionables para EPM y sus usuarios (**Hackatón Innóvate Grupo EPM 2026**).

---

## Acceso en Vivo para Evaluación (Jurados)

| Recurso | Enlace verificable | Descripción |
| :--- | :--- | :--- |
| **Video Pitch (3 minutos)** | [https://youtu.be/vI7FTlnk6cM](https://youtu.be/vI7FTlnk6cM) | Presentación oficial *«EnergiQ — Del Medidor AMI a la Acción»* (pública en YouTube). |
| **Aplicación Web (SPA · Modo EPM y Modo Hogar)** | [https://energiq-epm.vercel.app/](https://energiq-epm.vercel.app/) | Interfaz desplegada en Vercel sobre los 22 hogares anonimizados (`H01–H22`), con simulador El Niño, Estudio de Campaña App EPM y fichas imprimibles PDF. |
| **API REST y Swagger UI (OpenAPI)** | [https://energiq-api.onrender.com/docs](https://energiq-api.onrender.com/docs) | Documentación interactiva FastAPI para probar endpoints de portafolio, diagnósticos, simulación y exportables CSV. |
| **Estado del Servicio y Auditoría JSON** | [`/health`](https://energiq-api.onrender.com/health) · [`/api/diagnostics/data-status`](https://energiq-api.onrender.com/api/diagnostics/data-status) | Verificación en tiempo real de `artifacts_ready: true`, `dataset_mode: "epm_real"` y métricas auditadas. |
| **Repositorio Oficial** | [https://github.com/H3llz07/EnergiQ-EPM](https://github.com/H3llz07/EnergiQ-EPM) | Código fuente, pruebas, notebook reproducible de 9 fases y documentación técnica completa. |

> **Nota operativa:** El backend en Render corre en plan gratuito (hiberna tras ~15 min de inactividad). Si entra en reposo, el primer ingreso tarda ~30–45 s y el cliente web reintenta automáticamente hasta completar la carga.

---

## 1. Cobertura de los 5 Pilares del Reto

| Pilar | Solución en EnergiQ | Módulo principal |
| :--- | :--- | :--- |
| **1. Perfiles de consumo (24h)** | Segmentación K-Means robusta sobre rasgos ortogonales de espectro completo 24h (hora pico personal, bloque diurno, carga base nocturna, volatilidad y factor de carga) + detección de anomalías MAD estacional calibrada con filtro prosumidor solar. | [segmentation.py](src/energiq/analytics/segmentation.py), [ami_features.py](src/energiq/features/ami_features.py) |
| **2. Salud de pago (eje separado)** | Modelo supervisado en panel libre de fuga temporal (`GroupKFold` monotónico + calibración sigmoide OOF) que separa la probabilidad de mora (`days_overdue > 5` en facturas maduras + `dias_mora.csv`) del puntaje de eficiencia. | [tariff_risk.py](src/energiq/analytics/tariff_risk.py) |
| **3. Índice de Comportamiento Energético (ICE)** | Puntaje `0–100` relativo a pares, invariante al tamaño del hogar, con renormalización automática si faltan reactiva/voltaje y análisis de sensibilidad Spearman ($\rho$). | [ice.py](src/energiq/analytics/ice.py) |
| **4. Usos finales y Portafolio EPM (6+2)** | Desagregación estricta en 2 capas (Capa 1 medida 24h = `100 %`; Capa 2 orientativa en 5 señales NILM) que prioriza hasta 3 ofertas EPM cuantificadas en `kWh/mes` y `COP/mes`. | [end_uses.py](src/energiq/analytics/end_uses.py), [recommendations.py](src/energiq/analytics/recommendations.py) |
| **5. Estrategia y Simulador El Niño** | Simulador contrafactual (`Conservador`, `Base`, `Ambicioso`, `Personalizado`) con intervalos de confianza bootstrap al 90 % (`MW` evitados, `GWh` ahorrados, física `65 %` desplazamiento valle / `35 %` conservación neta y protección ante mora). | [simulation.py](src/energiq/analytics/simulation.py) |

---

## 2. Arquitectura del Repositorio

- **Core Analítico (`src/energiq/`):** Python `3.12` + **Polars** (`LazyFrame`), NumPy, SciPy, scikit-learn, Pydantic v2 y Typer CLI.
- **API (`apps/api/`):** FastAPI + Uvicorn + `ArtifactStore` cacheado por `mtime` + exportador OpenAPI (`apps/api/openapi.json`).
- **Frontend (`apps/web/`):** React 19 + React Router v8 (`ssr: false`) + Tailwind CSS v4 + Recharts 3 + fuentes locales `@fontsource/plus-jakarta-sans` (100 % offline) + tipos generados (`schema.d.ts`).
- **Notebook Reproducible (`notebooks/energiq_reproducible.ipynb`):** Recorrido técnico de **9 fases** en modo EPM-estricto importando directamente `src/energiq/` (incluye conciliación facturas↔AMI, espectro 24h, bandas CREG 101 120, puente NILM y Diseño de Piloto M&V IPMVP Opción C, sin código duplicado ni outputs en Git).

---

## 3. Arranque Rápido

### Opción A — Docker Compose (recomendado para evaluación)

**Modo demo sintético (`synthetic_demo`, funciona en un clon limpio sin datos privados):**
```powershell
wsl docker compose up --build
```
- Web SPA: `http://127.0.0.1:8080`
- API FastAPI + Swagger: `http://127.0.0.1:8000/docs`

**Modo datos reales EPM (`epm_real`, 100 % local):**
```powershell
uv sync --python 3.12
uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real
$env:DATASET_MODE = "epm_real"
wsl docker compose up --build
```

### Opción B — Ejecución Local (`uv` + `pnpm`)

```powershell
# 1. Instalar dependencias
uv sync --python 3.12
pnpm --dir apps/web install --frozen-lockfile

# 2. Auditar y ejecutar pipeline (usa data/raw/epm si copiaste datos-reto.zip, o synthetic)
uv run energiq audit --raw-dir data/raw/epm
uv run energiq run --raw-dir data/raw/epm --processed-dir data/processed --outputs-dir outputs --dataset-mode epm_real

# 3. Levantar API (terminal 1) y Web (terminal 2)
uv run uvicorn apps.api.main:app --reload --port 8000
pnpm --dir apps/web run dev
```

### Opción C — Notebook del Jurado y Entregables CSV

```powershell
# Ejecuta el notebook sobre data/raw/epm/ y exporta outputs/reporte_epm_jurados.html (gitignored)
uv run python scripts/export_jury_notebook.py
```

Para ver comandos detallados y pruebas rápidas con `curl`, consulta [QUICKGUIDE.md](QUICKGUIDE.md).

---

## 4. Privacidad y Gobernanza de Datos ([Sec. 13](Terminos_y_condiciones_Hackaton_2026.md))

- **Cero datos crudos en el repositorio:** `data/raw/`, `data/interim/`, `data/processed/*.parquet|json` y `outputs/` están excluidos en [.gitignore](.gitignore) y [.dockerignore](.dockerignore). No se suben CSVs, lecturas horarias ni tablas de facturas individuales.
- **Cero llamadas externas o LLMs en la nube sobre datos EPM:** toda la analítica y el explicador en español (`explainer.py`) se ejecutan 100 % en local.
- **Despliegue en nube protegido:** el entorno de evaluación ([energiq-epm.vercel.app](https://energiq-epm.vercel.app/) + [energiq-api.onrender.com/docs](https://energiq-api.onrender.com/docs)) opera en `DATASET_MODE=epm_real` sirviendo **exclusivamente artefactos procesados derivados anonimizados** (`H01–H22`, ~131 KB) cargados mediante un **Secret File** de Render (`/etc/secrets/epm_artifacts.tar.gz.b64`), con **0 bytes** de lecturas horarias ni facturas crudas en Git o en la nube. En clones limpios o entornos sin secreto, la aplicación opera en `DATASET_MODE=synthetic_demo` con bloqueo activo `403 Forbidden` si intentara leer artefactos `epm_real`.
- **Variables ausentes por protección de datos:** el dataset oficial no incluye `estrato`, `ubicación`, `tipo de vivienda` ni `notificaciones de la app`; EnergiQ no inventa estas columnas y documenta explícitamente sus supuestos en el pipeline, la UI (`/epm/auditoria`) y la metodología.

---

## 5. Marco Regulatorio y Fuentes Públicas Citadas (2022–2026)

| Ámbito de decisión | Entidad y documento | Vigencia | Consulta |
| :--- | :--- | :--- | :--- |
| Meta individual (`<90 %` crédito, `>110 %` recargo `+30 %`/`+50 %` y exención `PREPAGO`) | **CREG** — *Resoluciones CREG 101 120, 101 126 y 101 142 de 2026* (`creg.gov.co`) | 2026 | 2026-12-02 |
| Choque tarifario Base (`+15 %`), umbral de subsistencia `130 kWh` (>1.000 m s. n. m.) y subsidios | **EPM** — *Pliegos de Tarifas Energía Eléctrica Antioquia 2026* (`epm.com.co`) | 2026 | 2026-12-02 |
| Ventana punta del sistema (`18:00–21:59`, periodos XM 19–22) | **XM (CND)** — *Informes de Operación del SIN 2024–2025* (`xm.com.co`) | 2024–2025 | 2026-12-02 |
| Autogeneración colectiva / VPP (`SOLAR_COMUNITARIA`) y bidireccional (`SOLAR`) | **CREG** — *Resolución CREG 101 072 de 2025* y *CREG 174 de 2021* (`creg.gov.co`) | 2021–2025 | 2026-12-02 |
| Penalización de energía reactiva inductiva (`>50 %`) y `Factor M` | **CREG** — *Resolución CREG 015 de 2018* (`creg.gov.co`) | Vigente 2026 | 2026-12-02 |
| Bandas orientativas de usos finales residenciales (Capa 2 NILM) | **UPME / MinEnergía** — *PAI-PROURE 2022–2030 y Balance de Energía Útil (BEU)* (`upme.gov.co`) | 2022–2024 | 2026-12-02 |
| Cohorte de escalamiento (`250.000` hogares ≈ `8,5 %` de base EPM) y `PREPAGO` | **EPM** — *Informe de Gestión 2024–2025* + *CREG 101 001 de 2022* (`epm.com.co`) | 2022–2025 | 2026-12-02 |
| Rangos de respuesta a la demanda y reparto `65 %` traslado / `35 %` conservación neta | **The Brattle Group & LBNL** — *Evaluaciones de Demand Response residencial y TOU* (`brattle.com`) | 2024–2025 | 2026-12-02 |
| Equivalencia hídrica Cadena Nare–Guatapé (`3,83 GWh/Mm³`) | **XM / EPM / CAC** — *Especificación técnica y reservas útiles Peñol–Guatapé* (`xm.com.co`) | 2024–2026 | 2026-12-02 |
| Factores de emisión del SIN (`0,607` margen / `0,21742` promedio SIN) | **UPME / XM** — *Resolución UPME 000085 de 2026* (`upme.gov.co`) | 2026 | 2026-12-02 |

---

## 6. Documentación Técnica

- [01 — PRD](docs/01-PRD.md) · [02 — Arquitectura](docs/02-ARCHITECTURE.md) · [03 — Metodología Analítica](docs/03-ANALYTICAL-METHODOLOGY.md) · [04 — Sistema de Diseño](docs/04-DESIGN-SYSTEM.md) · [05 — Flujo de Equipo](docs/05-TEAM-WORKFLOW.md) · [06 — Guion Demo 3 min](docs/06-DEMO-SCRIPT-3MIN.md) · [07 — Resumen Resultados EPM (H01–H22)](docs/07-RESUMEN-RESULTADOS-EPM.md) · [08 — Propuesta Fase 2: Agente IA Local](docs/08-FASE2-AGENTE-IA-LOCAL.md) · [ADRs](docs/adr/)
