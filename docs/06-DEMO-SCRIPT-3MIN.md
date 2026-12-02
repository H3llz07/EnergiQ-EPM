# 06 — Guion de Demo de 3 Minutos (Microsoft Teams)

1. **0:00 – 0:35 | Rigor, auditoría e impacto (`/epm`):** presentar la cohorte real evaluada (`22` hogares, conciliación `facturas ↔ AMI` con mediana `0.995` en `321` ciclos), el conteo de hogares en riesgo de recargo **CREG 101 120 (`>110%`)** y la **Matriz de Impacto de los 5 Pilares** (*Hallazgo → Decisión → kWh y COP*).
2. **0:35 – 1:15 | Impacto macro ante El Niño (`/epm/el-nino`):** cambiar de escenario `Base` a `Conservador`/`Ambicioso` mostrando los 4 KPIs (`4.35 MW` evitados con IC 90%, `0.83 GWh`, `$643,3 M COP` ahorrados, `34.091` hogares `>110%` CREG 101 120 con `$122,6 M COP` evitados y exención `PREPAGO`, más `931` protegibles de mora) y la sección completa de supuestos sin truncar.
3. **1:15 – 2:15 | Del medidor a la acción (`/epm/clientes` → `/hogar/:id`):** abrir un hogar prioritario (p. ej. `H15` o `H06`/`H13`/`H16`), destacar la franja **Meta CREG 101 120 (2026)**, la curva 24h con **Hora pico personal** diferenciada de la **Ventana punta SIN (`18:00–21:00`)**, navegar en Usos Finales (2 capas con kWh y COP), usar el chip interactivo **NILM → Oferta EPM** hacia el simulador de alivio y consultar el explicador determinista 100 % local.
4. **2:15 – 3:00 | Defendibilidad sin fuga y M&V (`/epm/auditoria` + Notebook Fase 9):** mostrar validación `panel_oof_groupkfold` (`ROC-AUC`, `PR-AUC`, `Brier`), auditoría híbrida `"Cancelada"`, coherencia NILM (`0.833`), correlaciones BH-FDR, las **8 fuentes regulatorias 2022–2026**, y cerrar en el notebook reproducible de **9 fases** (`export_jury_notebook.py` + Piloto M&V IPMVP Opción C / DiD).

## Checklist Pre-Demo (Cierre: Jueves 3 de diciembre, 10:00 a. m.)
- [ ] `dataset_mode` coincide con los datos mostrados (`epm_real` en la entrega local).
- [ ] Backend (`:8000`) y Frontend (`:5173` o Docker `:8080`) arriba sin errores de consola.
- [ ] `outputs/reporte_epm_jurados.html` (9 fases) y `outputs/*.csv` listos para mostrar junto a [07 — Resumen Resultados EPM](07-RESUMEN-RESULTADOS-EPM.md).
