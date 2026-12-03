# 07 — Resumen de Resultados Derivados EPM (`H01–H22`)

> **Cumplimiento de Privacidad ([Sec. 13](../Terminos_y_condiciones_Hackaton_2026.md)):** Este documento contiene **exclusivamente indicadores agregados y derivados** sobre los identificadores anonimizados `H01–H22` del conjunto real (`dataset_mode = "epm_real"`). **No incluye** lecturas horarias crudas (`consumos.csv`), registros individuales de facturas (`facturas.csv`), montos de factura ni datos personales.

---

## 1. Resumen Ejecutivo de Cohorte y Conciliación (`epm_real`)

| Métrica de Auditoría y Modelado | Valor Verificado |
| :--- | :--- |
| **Cobertura AMI** | `22 / 22` hogares con cobertura suficiente (`>=72 h` válidas; `543` días cubiertos) |
| **Política híbrida `"Cancelada"` (`loader.py`)** | `345` filas brutas → `321` retenidas (`268` Pagada, `50` Pendiente, `3` Cancelada pagada), `24` excluidas (`22` sin soporte de pago, `2` duplicadas). Corte efectivo: `2026-09-14` |
| **Conciliación mensual `facturas ↔ AMI`** | `321` ciclos (`>=480 h` AMI): mediana `kWh facturado / kWh AMI = 0.995` (P25 `0.923` – P75 `1.065`) |
| **Ventana punta SIN y espectro 24h** | Punta SIN `18:00–22:00` (periodos XM `19–22`); `active_k = 3` segmentos (Silhouette `0.23`); **`10 / 22` hogares** con hora pico personal fuera de `18:00–22:00` |
| **Modelo supervisado de mora (`panel_oof_groupkfold`)** | `LogisticRegression (L2 monotónica + CalibratedSigmoid)`, 5 folds por hogar sin fuga: **`ROC-AUC = 0.693`**, **`PR-AUC = 0.609`**, **`Brier = 0.210`**, `7 / 22` hogares en riesgo alto, cartera en riesgo bajo choque `$954,930 COP/mes` |
| **CREG 101 120 / 126 / 142 (2026)** | `1 / 22` en `<90%` (crédito), `14 / 22` en `90–110%`, **`6 / 22` en `>110%`** (riesgo de recargo; exento en `PREPAGO`), `1 / 22` excluido por baja ocupación (`<20%` de meta) |
| **Usos finales 2 capas y Portafolio EPM** | Coherencia promedio NILM **`0.836`** (`0.84`); `66` recomendaciones trazadas (**`1,132.7 kWh/mes`** netos optimizables sin doble conteo / **`$779,838 COP/mes`**) |

---

## 2. Matriz Derivada por Hogar Anonimizado (`H01–H22`)

| Hogar | ICE (0–100) | Segmento | Hora pico 24h (Régimen) | Banda CREG 101 120 | Riesgo tarifario | Ofertas EPM recomendadas (Portafolio 6+2) |
| :---: | :---: | :--- | :--- | :--- | :---: | :--- |
| `H01` | `45.36` | Carga base elevada | `08:00` (`manana`) | `neutral_90_110` | Medio | Energía prepago, Solar comunitaria (VPP), EPM a tu puerta |
| `H02` | `63.07` | Pico nocturno marcado | `00:00` (`madrugada`) | `recargo_gt_110` | Alto | Energía prepago, Solar comunitaria (VPP), EPM a tu puerta |
| `H03` | `62.79` | Eficiente estable | `14:00` (`tarde`) | `recargo_gt_110` | Medio | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |
| `H04` | `67.18` | Eficiente estable | `21:00` (`punta_sin`) | `neutral_90_110` | Bajo | Solar comunitaria (VPP), Control de energía reactiva, Eficiencia energética |
| `H05` | `45.15` | Carga base elevada | `20:00` (`punta_sin`) | `neutral_90_110` | Medio | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H06` | `44.10` | Pico nocturno marcado | `21:00` (`punta_sin`) | `recargo_gt_110` | Alto | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |
| `H07` | `47.31` | Eficiente estable | `20:00` (`punta_sin`) | `credito_lt_90` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Eficiencia energética |
| `H08` | `61.09` | Eficiente estable | `06:00` (`manana`) | `neutral_90_110` | Bajo | EPM a tu puerta, Solar, Eficiencia energética |
| `H09` | `60.11` | Eficiente estable | `11:00` (`manana`) | `neutral_90_110` | Medio | Energía prepago, EPM a tu puerta, Eficiencia energética |
| `H10` | `59.85` | Eficiente estable | `19:00` (`punta_sin`) | `neutral_90_110` | Bajo | Solar, EPM a tu puerta, Eficiencia energética |
| `H11` | `38.90` | Carga base elevada | `10:00` (`manana`) | `baja_ocupacion` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Eficiencia energética |
| `H12` | `64.79` | Eficiente estable | `11:00` (`manana`) | `neutral_90_110` | Bajo | Solar, EPM a tu puerta, Eficiencia energética |
| `H13` | `54.68` | Eficiente estable | `21:00` (`punta_sin`) | `recargo_gt_110` | Bajo | Solar, Eficiencia energética, EPM a tu puerta |
| `H14` | `72.52` | Eficiente estable | `21:00` (`punta_sin`) | `neutral_90_110` | Medio | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H15` | `42.68` | Pico nocturno marcado | `21:00` (`punta_sin`) | `neutral_90_110` | Alto | Energía prepago, Solar + Baterías, Control de energía reactiva |
| `H16` | `49.16` | Carga base elevada | `21:00` (`punta_sin`) | `recargo_gt_110` | Alto | Energía prepago, Escudo tarifario y alertas de consumo, Solar comunitaria (VPP) |
| `H17` | `56.36` | Eficiente estable | `21:00` (`punta_sin`) | `recargo_gt_110` | Bajo | Solar comunitaria (VPP), EPM a tu puerta, Escudo tarifario |
| `H18` | `67.71` | Eficiente estable | `20:00` (`punta_sin`) | `neutral_90_110` | Bajo | Solar, EPM a tu puerta, Eficiencia energética |
| `H19` | `47.44` | Carga base elevada | `21:00` (`punta_sin`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Control de energía reactiva |
| `H20` | `59.46` | Eficiente estable | `12:00` (`tarde`) | `neutral_90_110` | Medio | Energía prepago, Eficiencia energética, EPM a tu puerta |
| `H21` | `62.46` | Eficiente estable | `10:00` (`manana`) | `neutral_90_110` | Alto | Energía prepago, EPM a tu puerta, Solar comunitaria (VPP) |
| `H22` | `65.51` | Eficiente estable | `14:00` (`tarde`) | `neutral_90_110` | Alto | Energía prepago, Solar comunitaria (VPP), Eficiencia energética |

---

## 3. Simulación Contrafactual El Niño (`outputs/escenarios_el_nino.csv`)

Cohorte escalada de referencia: **`250.000` hogares** (≈ `8,5 %` de la base residencial EPM), horizonte de **6 meses**, ventana punta SIN `18:00–22:00` (periodos XM `19–22`), reparto físico **65 % traslado a valle diurno (`06:00–17:00`) / 35 % conservación neta** y equivalencia sistémica Nare–Guatapé (`3,83 GWh/Mm³`) + UPME Res. `000085` de `2026` (`0,607` margen / `0,21742` piso SIN):

| Escenario | Adopción / Desplaz. / Alza | MW evitados en punta [IC 90%] | GWh ahorrados [IC 90%] | Ahorro cohorte (COP) | Recargo CREG evitado (COP) | Agua Nare–Guatapé (m³ / piscinas) | CO₂ evitado (tCO₂eq margen / SIN) | Protegibles de mora |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| **Conservador** | `15%` / `12%` / `+10%` | `1.216 MW` `[1.098, 1.332]` | `0.307 GWh` `[0.277, 0.336]` | `$214,837,955` | `$74,522,742` | `80,213 m³` (`32.1`) | `186.3` / `66.7` | `76` |
| **Base** | `30%` / `22%` / `+15%` | `4.477 MW` `[4.027, 4.884]` | `1.125 GWh` `[1.015, 1.231]` | `$787,739,091` | `$161,996,114` | `293,942 m³` (`117.6`) | `682.9` / `244.6` | `276` |
| **Ambicioso** | `50%` / `32%` / `+22%` | `10.841 MW` `[9.763, 11.840]` | `2.739 GWh` `[2.460, 2.984]` | `$1,909,670,682` | `$278,848,214` | `715,651 m³` (`286.3`) | `1,662.6` / `595.5` | `657` |

---

## 4. Matriz Ejecutiva de los 5 Pilares (`Hallazgo → Decisión → Energía → COP`)

| Pilar | Hallazgo | Decisión accionable | Impacto energético | Impacto económico (COP) |
| :--- | :--- | :--- | :--- | :--- |
| **1. Perfiles de consumo (24h)** | `3` perfiles conductuales (Silhouette `0.23`); `10/22` hogares tienen pico propio fuera de `18:00–22:00`. | Focalizar gestión por régimen horario 24h y programar pushes App EPM 1h antes del pico propio. | `3,293 kWh/mes` caracterizados (`1,132.7 kWh/mes` optimizables) | `$779,838 COP/mes` de oportunidad en la cohorte |
| **2. Salud de pago (eje separado)** | `7/22` hogares en riesgo tarifario alto; `AUC-PR OOF = 0.61` (`ROC-AUC = 0.69`) sin fuga. | Enrutar hogares vulnerables a Energía Prepago (`$0`, exenta CREG 101 120) y alertas preventivas. | `6/22` hogares superan `110%` de su meta diaria CREG 101 120 | `$954,930 COP/mes` en cartera expuesta bajo choque |
| **3. Índice ICE (0–100)** | `12/22` hogares con `ICE < 60` concentran brechas en curva punta y carga base. | Priorizar visitas técnicas y reconversión térmica en `ICE < 60` sin penalizar tamaño familiar. | `558.6 kWh/mes` ahorrables en el subgrupo `ICE < 60` | `$386,808 COP/mes` de alivio directo en facturas |
| **4. Usos finales NILM y Portafolio** | `66` recomendaciones trazadas a las `5` señales NILM y portafolio EPM 6+2 (coherencia `0.84`). | Desplegar ofertas priorizadas con lente financiero (`$0` primero + Payback en meses). | `1,132.7 kWh/mes` (`13,593 kWh/año` en muestra) | `$779,838 COP/mes` (`$9,358,052 COP/año`) |
| **5. Estrategia y Simulador El Niño** | Escenario Base (`+15%` tarifa, `30%` adopción) evita `4.477 MW` en punta, preserva `293,942 m³` en Nare–Guatapé y evita `682.9 tCO₂eq`. | Activar campaña de traslado a valle diurno (`06:00–17:00`) y migración preventiva a `PREPAGO`. | `1.125 GWh` en `6` meses (`250.000` hogares) | `$787,739,091 COP` ahorrados + `$161,996,114 COP` recargos CREG evitados |

---

## 5. Diseño del Piloto de Medición y Verificación (M&V — IPMVP Opción C / DiD)

Para pasar de potencial simulado a ahorro medido causalmente en campo, el Notebook Fase 9 y la pestaña `/epm/auditoria` (*Escalabilidad y Fase 2*) dimensionan el piloto estratificado por consumo mensual, régimen pico 24h y riesgo tarifario (horizonte `3–6` meses, ajuste climático CDD/HDD, potencia `80%`, $\alpha = 0.05$ bilateral, $\text{CV}_{\text{pico}} = 0.17$, `+15%` atrición):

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
| Ventana punta del sistema (`18:00–21:59`, periodos XM `19–22`) | **XM (CND)** — *Informes de Operación del SIN 2024–2025* | `xm.com.co` | 2024–2025 | 2026-12-02 |
| Solar Comunitaria (VPP) y Autogeneración | **CREG** — *Resoluciones CREG 101 072 de 2025 y CREG 174 de 2021* | `creg.gov.co` | 2021–2025 | 2026-12-02 |
| Control de energía reactiva inductiva (`>50%`) y `Factor M` | **CREG** — *Resolución CREG 015 de 2018* | `creg.gov.co` | Vigente 2026 | 2026-12-02 |
| Bandas orientativas de usos finales (Capa 2 NILM) | **UPME / MinEnergía** — *PAI-PROURE 2022–2030 y Balance de Energía Útil* | `upme.gov.co` | 2022–2024 | 2026-12-02 |
| Cohorte `250.000` hogares (`~8,5%` base EPM) y `PREPAGO` | **EPM / CREG** — *Informe de Gestión EPM 2024–2025 + CREG 101 001 de 2022* | `epm.com.co` | 2022–2025 | 2026-12-02 |
| Rangos de flexibilidad pico y reparto `65%` valle / `35%` neto | **The Brattle Group & LBNL** — *Evaluaciones de Demand Response residencial* | `brattle.com` | 2024–2025 | 2026-12-02 |
| Equivalencia hídrica Cadena Nare–Guatapé (`3,83 GWh/Mm³`) | **XM / EPM / CAC** — *Especificación técnica y energía útil Peñol–Guatapé* | `xm.com.co` | 2024–2026 | 2026-12-02 |
| Factores de emisión del SIN (`0,607` margen / `0,21742` promedio SIN) | **UPME / XM** — *Resolución UPME 000085 de 2026* | `upme.gov.co` | 2026 | 2026-12-02 |
