# 01 — PRD: EnergiQ ("Del Medidor a la Acción")

## 1. Problema y Oportunidad
EPM cuenta con mediciones horarias AMI, facturación mensual, pagos, cuentas y notificaciones de la app, pero necesita convertir esos datos en decisiones accionables de perfilamiento residencial, oferta comercial cuantificada y gestión de flexibilidad ante el fenómeno de El Niño, cumpliendo estrictamente la privacidad local de datos ([Sec. 13](Terminos_y_condiciones_Hackaton_2026.md)).

## 2. Usuarios Objetivo
1. **Equipos internos de EPM (analistas de energía y gestores comerciales):** evalúan el comportamiento de la cartera, priorizan clientes con mayor potencial de ahorro en kWh/COP, identifican exposición a alzas tarifarias y simulan MW evitados en punta y GWh ante El Niño.
2. **Cliente residencial (Modo Hogar):** comprende su Índice de Comportamiento Energético (ICE), anomalías, usos finales orientativos y simula cuánto ahorraría en kWh y COP al adoptar recomendaciones.

## 3. Trazabilidad de Entregables Obligatorios (T&C Sec. 10–11)
| Entregable | Capacidad EnergiQ | Evidencia |
| :--- | :--- | :--- |
| Tabla ICE, subíndices, usos finales estimados y segmento por hogar | `ice.py` + `segmentation.py` + `end_uses.py` | `outputs/tabla_ice_hogares.csv` + `/epm` |
| Ficha por cliente: oportunidades y portafolio en kWh y COP | `recommendations.py` + `explainer.py` | `/hogar/:id` + PDF vía `@media print` + JSON |
| Aporte ante El Niño: MW punta evitados, GWh ahorrados y riesgo tarifario | `simulation.py` + `tariff_risk.py` | `outputs/escenarios_el_nino.csv` + `/epm/el-nino` |
| Notebook/script reproducible + dashboard | `src/energiq/` + `notebooks/energiq_reproducible.ipynb` + Web | Ejecución `uv run` + UI React Router v8 |

## 4. Priorización MoSCoW
- **MUST:** `energiq audit`; ICE relativo a pares + sensibilidad; Riesgo Tarifario separado; Segmentación + anomalías MAD; Usos Finales 2 capas; Ofertas en kWh/COP; Simulador El Niño; Explicador determinista 100% local; Modo EPM + Modo Hogar sincronizados; Exportación CSV/JSON + PDF `@media print`; Banner visible en `synthetic_demo`.
- **SHOULD:** Comparación contra promedio de segmento; factor de potencia/voltaje si vienen en AMI; utilitario offline `OpenDataLoader PDF` para anexos PDF.
- **COULD:** Conector opcional Ollama + Instructor detrás de feature flag.
- **WON'T:** NILM de aparatos puntuales sin submedición; predicción de conversión sin histórico; envío de datos EPM a LLMs/APIs cloud.
