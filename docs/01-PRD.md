# 01 — PRD: EnergiQ ("Del Medidor a la Acción")

## 1. Problema y Oportunidad
EPM cuenta con mediciones horarias AMI, facturación mensual/estados de recaudo, cartera abierta y registro de clientes, y necesita convertir esos datos en decisiones accionables de perfilamiento residencial 24h, oferta comercial cuantificada y gestión de flexibilidad ante el fenómeno de El Niño, cumpliendo estrictamente la privacidad local de datos ([Sec. 13](../Terminos_y_condiciones_Hackaton_2026.md)).

> **Nota sobre campos ausentes por privacidad ([Sec. 13](../Terminos_y_condiciones_Hackaton_2026.md)):** el conjunto oficial de EPM (`data/raw/epm/`) no incluye `estrato`, `ubicación`, `tipo de vivienda` ni `notificaciones de la app`. EnergiQ no inventa ni imputa estas columnas y adapta dinámicamente la estratificación (`"Portafolio global"`), las correlaciones y la trazabilidad en el pipeline y la UI.

## 2. Usuarios Objetivo
1. **Equipos internos de EPM (analistas de energía y gestores comerciales):** evalúan el comportamiento horario 24h de la cartera, priorizan clientes con mayor potencial de ahorro en kWh/COP y exposición a recargos CREG 101 120 (`>110%`), identifican riesgo de mora en eje separado y simulan MW evitados en punta, GWh y COP ante El Niño.
2. **Cliente residencial (Modo Hogar):** comprende su Índice de Comportamiento Energético (ICE), su hora pico personal 24h frente a la punta del SIN (`18:00–21:00`), su banda y meta individual **CREG 101 120 de 2026**, usos finales en 2 capas conectados a ofertas EPM y simulación de alivio mensual en kWh y COP.

## 3. Trazabilidad de Entregables Obligatorios (T&C Sec. 10–11)
| Entregable | Capacidad EnergiQ | Evidencia |
| :--- | :--- | :--- |
| Tabla ICE, subíndices, espectro 24h, banda CREG y segmento por hogar | `ice.py` + `segmentation.py` + `end_uses.py` | `outputs/tabla_ice_hogares.csv` + `/epm` + [07 — Resumen EPM](07-RESUMEN-RESULTADOS-EPM.md) |
| Ficha por cliente: pico 24h, meta CREG, señales NILM y portafolio en kWh/COP | `recommendations.py` + `explainer.py` | `/hogar/:id` + PDF vía `@media print` + JSON |
| Aporte ante El Niño: MW punta (IC 90%), GWh, COP y CREG 101 120 | `simulation.py` + `tariff_risk.py` | `outputs/escenarios_el_nino.csv` + `/epm/el-nino` |
| Notebook reproducible (9 fases, Piloto M&V) + dashboard web | `src/energiq/` + `notebooks/energiq_reproducible.ipynb` + Web | `scripts/export_jury_notebook.py` + UI React Router v8 |

## 4. Priorización MoSCoW
- **MUST:** `energiq audit` con conciliación `facturas ↔ AMI` y auditoría `"Cancelada"`; ICE relativo a pares e invarianza de tamaño; Riesgo Tarifario separado (`panel_oof_groupkfold` sin fuga); Segmentación 6D + anomalías MAD estacional; Usos Finales 2 capas + puente interactivo NILM→Ofertas; Simulador El Niño con COP, IC 90% y CREG 101 120; Explicador determinista 100% local; Diseño de Piloto M&V (IPMVP Opción C / DiD); Modo EPM + Modo Hogar sincronizados; Exportación CSV/JSON + PDF `@media print`; Banner visible en `synthetic_demo`.
- **SHOULD:** Comparación contra promedio de segmento; factor de potencia/voltaje cuando vienen en AMI; soporte de generación distribuida solar (`SOLAR` y `SOLAR_COMUNITARIA`).
- **COULD:** Conector local opcional detrás de feature flag (nunca en la nube sobre datos EPM).
- **WON'T:** NILM de aparatos puntuales sin submedición; predicción de conversión sin histórico; envío de datos EPM a LLMs o APIs externas.
