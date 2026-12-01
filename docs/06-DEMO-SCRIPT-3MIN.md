# 06 — Guion de Demo de 3 Minutos (Microsoft Teams)

1. **0:00 – 0:30 | Problema y rigor (`/epm`):** presentar la cartera analizada, calidad del dataset real y por qué el ICE mide comportamiento relativo a pares sin castigar hogares grandes ni mezclar mora.
2. **0:30 – 1:15 | Impacto macro ante El Niño (`/epm/el-nino`):** cambiar de escenario Base a Conservador/Ambicioso mostrando MW evitados en punta, GWh ahorrados y clientes vulnerables en eje separado con supuestos transparentes.
3. **1:15 – 2:15 | Del medidor a la acción (`/epm/clientes` → `/hogar/:id`):** abrir un hogar prioritario, mostrar curva 24h con anomalías, usos finales en 2 capas (medido vs. orientativo), activar 2 mejoras en el simulador personal viendo kWh/COP y consultar el explicador determinista 100% local.
4. **2:15 – 3:00 | Defendibilidad y reproducibilidad (`/epm/auditoria` + Notebook):** mostrar validación OOF del modelo supervisado (`ROC-AUC`, `PR-AUC`, `Brier`), coherencia NILM, el panel de **Correlaciones y Hallazgos claros**, sensibilidad Spearman del ICE, Silhouette de segmentos y confirmar ejecución local reproducible desde cero (`uv run` + `energiq_reproducible.ipynb`).

## Checklist Pre-Demo (Cierre: Jueves 3 de diciembre, 10:00 a. m.)
- [ ] `dataset_mode` coincide con los datos mostrados (`epm_real` en la entrega final del jueves 3 de diciembre, 10:00 a. m.).
- [ ] Backend (`:8000`) y Frontend (`:5173`) arriba sin errores de consola.
- [ ] Pestaña de `energiq_reproducible.ipynb` y `outputs/*.csv` listos para mostrar.
