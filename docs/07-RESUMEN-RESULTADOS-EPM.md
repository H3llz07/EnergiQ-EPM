# 07 — Resumen de Resultados Derivados EPM (`H01–H22`)

> **Cumplimiento de Privacidad ([Sec. 13](../Terminos_y_condiciones_Hackaton_2026.md)):** Este documento contiene **exclusivamente indicadores agregados y derivados** sobre los identificadores anonimizados `H01–H22` del conjunto real (`dataset_mode = "epm_real"`). **No incluye** lecturas horarias crudas (`consumos.csv`), registros individuales de facturas (`facturas.csv`), montos de factura ni datos personales.

---

## 1. Resumen Ejecutivo de Cohorte y Conciliación (`epm_real`)

| Métrica de Auditoría y Modelado | Valor Verificado |
| :--- | :--- |
| **Cobertura AMI** | `22 / 22` hogares con cobertura suficiente (`>=72 h` válidas) |
| **Política híbrida `"Cancelada"` (`loader.py`)** | `345` filas brutas → `321` retenidas (`268` Pagada, `50` Pendiente, `3` Cancelada pagada), `24` excluidas (`22` sin soporte de pago, `2` duplicadas). Corte efectivo: `2026-09-14` |
| **Conciliación mensual `facturas ↔ AMI`** | `321` ciclos (`>=480 h` AMI): mediana `kWh facturado / kWh AMI = 0.995` (P25 `0.923` – P75 `1.065`) |
| **Segmentación K-Means 6D (24h)** | `active_k = 4` segmentos robustos; `18 / 22` hogares con hora pico personal fuera de `18:00–20:59` |
| **Modelo supervisado de mora (`panel_oof_groupkfold`)** | `LogisticRegression (L2 monotónica + CalibratedSigmoid)`, 5 folds por hogar sin fuga: `ROC-AUC = 0.638`, `PR-AUC = 0.494`, `Brier = 0.235`, `13 / 22` hogares en riesgo alto, cartera en riesgo bajo choque `$1,780,176 COP/mes` |
| **CREG 101 120 / 126 / 142 (2026)** | `2 / 22` en banda `<90%` (crédito/incentivo), `17 / 22` en `90–110%`, `3 / 22` en banda `>110%` (riesgo de recargo; exento si opera en `PREPAGO`) |
| **Usos finales 2 capas y Portafolio EPM** | Coherencia promedio NILM `0.833`; `66` recomendaciones trazadas (`1,109.6 kWh/mes` y `$868,257 COP/mes` en muestra) |

---

## 2. Matriz Derivada por Hogar Anonimizado (`H01–H22`)

| Hogar | ICE (0–100) | Segmento | Hora pico 24h (Régimen) | Banda CREG 101 120 | Riesgo tarifario | Ofertas EPM recomendadas (Portafolio 6+2) |
| :---: | :---: | :--- | :--- | :--- | :---: | :--- |
| `H01` | `45.21` | Consumo irregular | `08:00` (`manana`) | `neutral_90_110` | Alto | Energía prepago, Solar comunitaria (VPP), EPM a tu puerta |
| `H02` | `63.16` | Carga base elevada | `00:00` (`madrugada`) | `neutral_90_110` | Alto | Energía prepago, Solar comunitaria (VPP), EPM a tu puerta |
| `H03` | `63.00` | Pico nocturno marcado | `14:00` (`tarde`) | `neutral_90_110` | Alto | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |
| `H04` | `71.58` | Eficiente estable | `21:00` (`noche_tardia`) | `neutral_90_110` | Bajo | Solar comunitaria (VPP), Control de energía reactiva, Eficiencia energética |
| `H05` | `45.99` | Eficiente estable | `20:00` (`punta_sin`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H06` | `47.96` | Carga base elevada | `21:00` (`noche_tardia`) | `recargo_gt_110` | Alto | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |
| `H07` | `49.18` | Pico nocturno marcado | `20:00` (`punta_sin`) | `credito_lt_90` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Eficiencia energética |
| `H08` | `61.71` | Consumo irregular | `06:00` (`manana`) | `neutral_90_110` | Bajo | EPM a tu puerta, Eficiencia energética, Solar comunitaria (VPP) |
| `H09` | `60.66` | Consumo irregular | `11:00` (`manana`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Eficiencia energética |
| `H10` | `60.36` | Pico nocturno marcado | `19:00` (`punta_sin`) | `neutral_90_110` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Eficiencia energética |
| `H11` | `39.42` | Consumo irregular | `10:00` (`manana`) | `credito_lt_90` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Eficiencia energética |
| `H12` | `65.47` | Consumo irregular | `11:00` (`manana`) | `neutral_90_110` | Bajo | Solar, EPM a tu puerta, Eficiencia energética |
| `H13` | `57.57` | Pico nocturno marcado | `21:00` (`noche_tardia`) | `recargo_gt_110` | Bajo | Solar + Baterías, Eficiencia energética, EPM a tu puerta |
| `H14` | `73.51` | Eficiente estable | `21:00` (`noche_tardia`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H15` | `15.32` | Carga base elevada | `21:00` (`noche_tardia`) | `neutral_90_110` | Alto | Energía prepago, Solar + Baterías, Control de energía reactiva |
| `H16` | `52.08` | Carga base elevada | `21:00` (`noche_tardia`) | `recargo_gt_110` | Alto | Energía prepago, Escudo tarifario y alertas de consumo, Solar comunitaria (VPP) |
| `H17` | `60.20` | Consumo irregular | `21:00` (`noche_tardia`) | `neutral_90_110` | Medio | Solar comunitaria (VPP), EPM a tu puerta, Escudo tarifario |
| `H18` | `69.34` | Eficiente estable | `20:00` (`punta_sin`) | `neutral_90_110` | Bajo | EPM a tu puerta, Eficiencia energética, Control de energía reactiva |
| `H19` | `48.99` | Eficiente estable | `21:00` (`noche_tardia`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Control de energía reactiva |
| `H20` | `59.47` | Consumo irregular | `12:00` (`tarde`) | `neutral_90_110` | Alto | Energía prepago, Eficiencia energética, EPM a tu puerta |
| `H21` | `62.77` | Eficiente estable | `10:00` (`manana`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H22` | `65.93` | Eficiente estable | `14:00` (`tarde`) | `neutral_90_110` | Alto | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |

---

## 3. Simulación Contrafactual El Niño (`outputs/escenarios_el_nino.csv`)

Cohorte escalada de referencia: **`250.000` hogares** (≈ `8,5 %` de la base residencial EPM), horizonte de **6 meses**, reparto físico **65 % traslado a valle / 35 % conservación neta** y valoración económica con tarifa efectiva real por hogar.

| Escenario | Adopción / Desplaz. / Alza | MW evitados en punta [IC 90%] | GWh ahorrados [IC 90%] | Ahorro energético cohorte (COP) | Riesgo CREG >110% (cohorte) | Recargo CREG evitado (COP) | Protegibles de mora |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Conservador** | `15%` / `12%` / `+10%` | `1.182 MW` `[1.063, 1.296]` | `0.239 GWh` `[0.201, 0.245]` | `$175,449,545` | `34,091` (`3/22`) | `$56,740,539` | `254` |
| **Base** | `30%` / `22%` / `+15%` | `4.352 MW` `[3.899, 4.753]` | `0.830 GWh` `[0.737, 0.898]` | `$643,314,886` | `34,091` (`3/22`) | `$122,588,128` | `931` |
| **Ambicioso** | `50%` / `32%` / `+22%` | `10.545 MW` `[9.453, 11.523]` | `2.000 GWh` `[1.787, 2.178]` | `$1,559,551,364` | `34,091` (`3/22`) | `$214,142,457` | `2,253` |

---

## 4. Matriz Ejecutiva de los 5 Pilares (`Hallazgo → Decisión → Energía → COP`)

| Pilar | Hallazgo | Decisión accionable | Impacto energético | Impacto económico (COP) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Perfiles de consumo (24h)** | `4` perfiles conductuales (Silhouette `0.17`); `18/22` hogares tienen pico propio fuera de `18:00–21:00`. | Focalizar gestión por régimen horario 24h en vez de campañas únicas nocturnas. | `3,293 kWh/mes` caracterizados (`1,109.6 kWh/mes` optimizables) | `$868,257 COP/mes` de oportunidad en la cohorte |
| **2. Salud de pago (eje separado)** | `13/22` hogares en riesgo tarifario alto; `AUC-PR OOF = 0.49` sin fuga. | Enrutar hogares vulnerables a Energía Prepago (exenta CREG 101 120) y alertas preventivas. | `3/22` hogares superan `110%` de su meta diaria CREG 101 120 | `$1,780,176 COP/mes` en cartera expuesta bajo choque |
| **3. Índice ICE (0–100)** | `10/22` hogares con `ICE < 60` concentran brechas en curva punta y carga base. | Priorizar visitas técnicas y reconversión térmica en `ICE < 60` sin penalizar tamaño del hogar. | `475.0 kWh/mes` ahorrables en el subgrupo `ICE < 60` | `$371,728 COP/mes` de alivio directo en facturas |
| **4. Usos finales NILM y Portafolio** | `66` recomendaciones trazadas a las `5` señales NILM y portafolio EPM 6+2 (coherencia `0.83`). | Desplegar ofertas priorizadas por señal dominante (`Solar+Baterías`, `Reactiva`, `Prepago`, `EPM a tu puerta`). | `1,109.6 kWh/mes` (`13,315 kWh/año` en muestra) | `$868,257 COP/mes` (`$10,419,080 COP/año`) |
| **5. Estrategia y Simulador El Niño** | Escenario Base (`+15%` tarifa, `30%` adopción) evita `4.352 MW` en punta y protege `931` hogares en cohorte. | Activar campaña `65%/35%` y migración preventiva a `PREPAGO` antes del pico de escasez. | `0.83 GWh` en `6` meses (`250.000` hogares) | `$643,314,886 COP` ahorrados + `$122,588,128 COP` recargos CREG evitados |

---

## 5. Diseño del Piloto de Medición y Verificación (M&V — IPMVP Opción C / DiD)

Para pasar de potencial simulado a ahorro medido causalmente en campo, el Notebook Fase 9 calcula el dimensionamiento muestral estratificado por consumo mensual, régimen pico 24h y riesgo tarifario (horizonte `3–6` meses, ajuste climático CDD/HDD, potencia `80%`, $\alpha = 0.05$ bilateral, $\text{CV}_{\text{pico}} = 0.17$, `+15%` atrición):

| Protocolo | Efecto Mínimo Detectable (MDE) | Hogares por brazo | Total (Tratamiento + Control) |
| :--- | :---: | :---: | :---: |
| **IPMVP Opción C + RCT / DiD pareado** | `5%` | `216` | `432` hogares |
| **IPMVP Opción C + RCT / DiD pareado** | `8%` | `85` | `170` hogares |
| **IPMVP Opción C + RCT / DiD pareado** | `10%` | `55` | `110` hogares |

---

## 6. Fuentes Regulatorias y Sectoriales Citadas (2022–2026)

| Ámbito de decisión | Entidad y documento | Dominio | Vigencia | Consulta |
| :--- | :--- | :--- | :---: | :---: |
| Meta individual (`<90%` crédito, `>110%` recargo y exención `PREPAGO`) | **CREG** — *Resoluciones CREG 101 120, 101 126 y 101 142 de 2026* | `creg.gov.co` | 2026 | 2026-12-02 |
| Choque tarifario Base (`+15%`), subsistencia `130 kWh` y subsidios | **EPM** — *Pliegos de Tarifas de Energía Eléctrica Antioquia 2026* | `epm.com.co` | 2026 | 2026-12-02 |
| Ventana punta del sistema (`18:00–20:59`) | **XM (CND)** — *Informes de Operación del SIN 2024–2025* | `xm.com.co` | 2024–2025 | 2026-12-02 |
| Solar Comunitaria (VPP) y Autogeneración | **CREG** — *Resoluciones CREG 101 072 de 2025 y CREG 174 de 2021* | `creg.gov.co` | 2021–2025 | 2026-12-02 |
| Control de energía reactiva inductiva (`>50%`) y `Factor M` | **CREG** — *Resolución CREG 015 de 2018* | `creg.gov.co` | Vigente 2026 | 2026-12-02 |
| Bandas orientativas de usos finales (Capa 2 NILM) | **UPME / MinEnergía** — *PAI-PROURE 2022–2030 y Balance de Energía Útil* | `upme.gov.co` | 2022–2024 | 2026-12-02 |
| Cohorte `250.000` hogares (`~8,5%` base EPM) y `PREPAGO` | **EPM / CREG** — *Informe de Gestión EPM 2024–2025 + CREG 101 001 de 2022* | `epm.com.co` | 2022–2025 | 2026-12-02 |
| Rangos de flexibilidad pico y reparto `65%` valle / `35%` neto | **The Brattle Group & LBNL** — *Evaluaciones de Demand Response residencial* | `brattle.com` | 2024–2025 | 2026-12-02 |
