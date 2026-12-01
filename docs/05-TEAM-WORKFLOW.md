# 05 — Flujo de Equipo (Julian `@H3llz07` + Jhonatan `@JhonatanM2005`)

## 1. Propiedad por Tajadas Verticales (Vertical Slices)
| Bloque | Dueño | Python (`src/energiq/`) | API (`apps/api/routers/`) | Web (`apps/web/app/routes/`) |
| :--- | :--- | :--- | :--- | :--- |
| **Bloque A** | Jhonatan (`@JhonatanM2005`) | `ingestion/`, `features/`, `analytics/{ice,segmentation,correlations}.py` | `diagnostics.py`, `portfolio.py` | `landing.tsx`, `ingresar.tsx`, `epm._index.tsx`, `epm.clientes.tsx`, `epm.auditoria.tsx` (`EQ-02`–`EQ-06`, `EQ-16`) |
| **Bloque B** | Julian (`@H3llz07`) | `synthetic/`, `audit/`, `analytics/{tariff_risk,end_uses,recommendations,simulation,explainer}.py` | `el_nino.py`, `exports.py`, `households.py` | `epm.el-nino.tsx`, `hogar.$id.tsx` (`EQ-07`–`EQ-10`) |

## 2. Flujo Git y Protección de `main`
- Repositorio `H3llz07/EnergiQ-EPM` con `main` protegida: todo cambio entra vía PR con `Closes #<issue>` y CI en verde (`hooks-and-lint`, `python-tests`, `web-typecheck-and-openapi`).
- **Auto-merge (Squash)** habilitado con `0` approvals humanos requeridos y borrado automático de rama para no bloquear entregas en paralelo.
- Ramas cortas (`<24h`): `<type>/<dev>/<scope>-<slug>` (`feat/julian/...`, `feat/jhonatan/...`).

## 3. Reglas Anti-Colisión y Sincronización entre Agentes
1. Antes de trabajar: `git fetch origin && git rebase origin/main` y `git log -n 10 --oneline`.
2. `apps/api/main.py` y `apps/web/app/routes.ts`: mantener registros en **orden alfabético**.
3. `apps/api/routers/el_nino.py` se mantiene separado de `portfolio.py`.
4. `schema.d.ts` nunca se edita manualmente; se regenera desde `openapi.json`.
5. Commits convencionales en inglés sin `Co-Authored-By` ni atribución de IA.

## 4. Cronograma Oficial y Cierre Real
- **Martes 1 de diciembre:** recepción e ingesta del dataset real EPM (`uv run energiq audit` → ajuste de `configs/schema_mapping.yaml` → `uv run energiq run --dataset-mode epm_real`).
- **Miércoles 2 de diciembre:** validación integral de métricas (`ROC-AUC`, `PR-AUC`, `Brier`, coherencia NILM, correlaciones Spearman), pruebas end-to-end y congelamiento de código en `main`.
- **Jueves 3 de diciembre, 10:00 a. m. (Cierre Oficial):** entrega final de repositorio, artefactos `outputs/*.csv`, `notebooks/energiq_reproducible.ipynb` y sustentación en vivo.
