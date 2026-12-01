---
name: energiq-dataset-adaptation
description: Protocolo del martes para adaptar EnergiQ al dataset real de EPM tras ejecutar energiq audit.
---

# Adaptación al Dataset Real de EPM

1. Copiar archivos entregados por EPM en `data/raw/` (nunca fuera ni versionados).
2. Ejecutar `uv run energiq audit` y revisar columnas detectadas, faltantes, duplicados, rango temporal y cobertura por hogar.
3. Si EPM entrega anexo técnico o catálogo en PDF, ejecutar `uv run python scripts/extract_epm_pdf.py <archivo.pdf>` (offline, `opendataloader-pdf`).
4. Actualizar `configs/schema_mapping.yaml` (y `configs/offers_catalog.yaml` / `configs/el_nino_scenarios.yaml` con parámetros reales).
5. Calibrar pesos del ICE y `k` clusters según evidencia, luego ejecutar `uv run energiq run --dataset-mode epm_real`.
6. Verificar que `GET /api/diagnostics/data-status` reporte `dataset_mode: "epm_real"` y que `DemoBanner` desaparezca en la UI.
