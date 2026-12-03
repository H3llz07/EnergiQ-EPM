# 06 — Guion de Pitch de 3 Minutos a Dos Voces (YouTube + Final EPM)

> **Tiempo estricto:** `3:00` minutos (`180 s`, meta ensayo `2:50–2:55`).
> **Formato:** **Jhonatan (`0:00–1:30`)** presenta problema, rigor en cartera y Simulador El Niño; **Julian (`1:30–3:00`)** toma el control en operación comercial/campañas, ficha individual del hogar, auditoría sin fuga y escalabilidad/Fase 2.
> **Regla de oro:** mostrar siempre producto real corriendo (`epm_real`) y cifras verificadas.

---

## Guion Cronometrado Segundo a Segundo

### Bloque 1 — Jhonatan (`0:00 – 1:30`)

#### `0:00 – 0:20` | Apertura y Gancho (`/` o inicio directo en `/epm`)
- **En pantalla:** Logo Grupo EPM + vista `/epm` cargada.
- **Voz (Jhonatan):**
  > *"Durante El Niño, cada kilovatio en hora punta vacía embalses como Guatapé y presiona la tarifa de casi tres millones de hogares EPM. El reto empieza en casa: ¿cómo pasamos de millones de lecturas AMI a decisiones medibles en kilovatios y pesos sin sacar un solo dato de la infraestructura local? Soy Jhonatan, y junto a Julian creamos **EnergiQ**."*

#### `0:20 – 0:55` | Rigor, Hallazgos 24h y Matriz de 5 Pilares (`/epm`)
- **En pantalla:** KPIs ejecutivos de `/epm`, tarjeta de **Riesgo Tarifario separado** y **Matriz de Impacto de los 5 Pilares** al hacer scroll.
- **Voz (Jhonatan):**
  > *"Auditar los 22 hogares reales de EPM reveló tres hallazgos clave. Primero: conciliamos 321 ciclos de facturación contra el medidor AMI con mediana **0,995** y política explícita sobre facturas canceladas. Segundo: **10 de 22 hogares tienen su pico personal fuera de la punta del sistema (18:00–22:00)**, así que las campañas genéricas nocturnas fallan casi en la mitad de los clientes. Tercero: el **ICE (0–100)** mide eficiencia por pares sin castigar tamaño familiar, mientras la mora vive en un eje separado — identificando **6 hogares sobre la banda >110 % de la CREG 101 120** y **$780 mil pesos mensuales** optimizables."*

#### `0:55 – 1:30` | Impacto Macro ante El Niño, Guatapé y CO₂ (`/epm/el-nino`)
- **En pantalla:** Clic en **Simulador El Niño**, cambiar brevemente `Conservador → Base`, señalar los 4 KPIs y bajar a la franja **Equivalencia sistémica Nare–Guatapé y CO₂**.
- **Voz (Jhonatan):**
  > *"En el simulador El Niño, con adopción base del 30 % y traslado al valle diurno de 06:00 a 17:00, evitamos **4,48 megavatios en punta** con intervalo bootstrap al 90 % y ahorramos **1,13 gigavatios-hora** en 6 meses: **787 millones de pesos** para las familias y **162 millones** en recargos CREG evitados gracias a la exención de **Energía Prepago**. Con factores públicos de XM y UPME 2026, eso equivale a preservar **294 mil metros cúbicos en la cadena Nare–Guatapé** — unas **118 piscinas olímpicas** — y evitar hasta **683 toneladas de CO₂** térmico. Julian nos muestra ahora cómo convertimos esto en acción hogar por hogar."*

---

### Bloque 2 — Julian (`1:30 – 3:00`)

#### `1:30 – 1:55` | Operación Comercial, Lente Financiero `$0` y Campaña App EPM (`/epm/clientes`)
- **En pantalla:** Abrir `/epm/clientes`, activar el filtro **"Solo inversión $0 (Quick Wins)"**, mostrar badges de **Payback** y abrir **"Estudio de Campaña App EPM"**.
- **Voz (Julian):**
  > *"Gracias, Jhonatan. En Cartera Prioritaria pasamos del diagnóstico a la caja: nuestro lente financiero separa acciones de **inversión $0** — como Prepago, Solar Comunitaria VPP y Escudo Tarifario — de soluciones con **Payback en meses**. Y con un clic generamos la **Campaña para la App EPM**: no enviamos notificaciones a ciegas a las 6 de la tarde; programamos cada alerta **una hora antes del pico personal 24h del hogar** y exportamos el CSV listo para operación."*

#### `1:55 – 2:22` | Del Medidor a la Acción Individual (`/hogar/H16`)
- **En pantalla:** Abrir `H16` (banda CREG `>110%`, riesgo alto), mostrar curva 24h con pico personal, cambiar a pestaña **Usos Finales (2 Capas)** y pulsar el chip NILM → Oferta EPM hacia el simulador + vista previa push App EPM.
- **Voz (Julian):**
  > *"En la ficha de **H16** — en recargo CREG >110 % y riesgo alto — distinguimos su curva horaria frente a la punta del SIN. Desagregamos en **dos capas**: lo medido 100 % en bloques 24h alimenta los modelos, y nuestras **5 señales NILM orientativas** (sin inventar aparatos) se conectan directo con el portafolio 6+2 de EPM. Al activar **Energía Prepago**, la simulación calcula su nueva factura, el alivio de mora sin doble conteo, y genera al instante la notificación local y ficha PDF imprimible."*

#### `2:22 – 2:48` | Rigor Sin Fuga, M&V y Fase 2 Agente IA On-Premise (`/epm/auditoria`)
- **En pantalla:** Abrir `/epm/auditoria` (mostrar `GroupKFold sin fuga` + `BH-FDR` + `10 fuentes 2022–2026`), luego hacer clic en la pestaña **"Escalabilidad y Fase 2"**.
- **Voz (Julian):**
  > *"Todo es auditable y sin fuga temporal: validación `GroupKFold` por hogar (`ROC-AUC 0,69`, `PR-AUC 0,61`), significancia ajustada BH-FDR y 10 fuentes regulatorias 2022–2026. Para pasar de potencial simulado a ahorro observado en campo, ya diseñamos el **piloto causal IPMVP Opción C / Diferencias en Diferencias** (`110` a `432` hogares). Y sobre nuestra API OpenAPI ya queda lista la **Fase 2**: conectar un **Copiloto SLM on-premise dentro de EPM** con *tool-calling* determinista, cero alucinaciones numéricas y cero bytes hacia la nube."*

#### `2:48 – 3:00` | Cierre Conjunto (Jhonatan + Julian)
- **En pantalla:** Notebook reproducible de 9 fases / reporte HTML + vista `/epm`.
- **Voz (Julian):**
  > *"Todo corre 100 % reproducible con un comando en Polars, FastAPI, Docker y un notebook de 9 fases."*
- **Voz (Jhonatan):**
  > *"EnergiQ: inteligencia horaria para proteger el agua, las finanzas del hogar y la red de EPM. Muchas gracias."*

---

## Banco de Q&A Calibrado a los 5 Jurados

| Jurado | Perfil | Pregunta difícil probable | Respuesta exacta respaldada por código/datos |
| :--- | :--- | :--- | :--- |
| **Pedro Alejandro Eusse** | Ing. electricista, 17 años en centrales EPM (Guadalupe/La Sierra) y renovables | *¿De dónde salen los `293.942 m³` en Guatapé y cómo justifican el 65 %/35 % sin inventar impacto?* | Usamos el factor de cadena publicado por XM/EPM/CAC para Peñol–Guatapé (`4.096 GWh / 1.070,21 Mm³ = 3,83 GWh/Mm³`), etiquetado explícitamente como equivalencia sistémica orientativa, junto al reparto Brattle/LBNL (65 % traslado a valle diurno `06:00–17:00` / 35 % conservación neta) sin pico rebote, diferenciando siempre *potencial simulado* de *ahorro observado* (medible en el piloto IPMVP Opción C). |
| **Pedro Alejandro Eusse** | Renovables y red | *¿Cómo recomiendan Solar si no tienen tipo de vivienda (casa vs. apartamento)?* | Documentamos explícitamente esa omisión de privacidad en `audit_metrics.json` y `/epm/auditoria`. Exigimos consumo `>130 kWh/mes` (umbral de subsistencia >1.000 m s. n. m.) como filtro económico de `SOLAR`, y cuando no hay techo o hay restricción habitacional priorizamos `SOLAR_COMUNITARIA` (VPP, CREG 101 072 de 2025) con inversión `$0`. |
| **Carlos Enrique Vélez** | Ing. mecánico, MBA Finanzas, +23 años en servicios públicos | *¿Por qué un hogar con mora alta recibe recomendaciones si no puede pagar paneles solares de $4,5 M?* | Por eso creamos el **Lente Financiero**: el filtro **Inversión `$0` (Quick Wins)** y el cálculo de **Payback en meses**. Para hogares en mora o CREG `>110%` priorizamos primero `PREPAGO` (`$0`, exención legal CREG 101 120), `ESCUDO_TARIFARIO` (`$0`) y `SOLAR_COMUNITARIA` (`$0`). |
| **Carlos Enrique Vélez** | Finanzas y tarifa | *¿Con qué tarifa valoran los pesos ahorrados? ¿Inflan el ahorro con tarifa plena?* | No. `resolve_effective_tariff_vector` calcula la tarifa efectiva neta post-subsidio desde `active_unit_cop * (1 - subsidio)` o factura/kWh por hogar (con cota `[250, 1500]` COP/kWh y fallback `$770/kWh`), sin doble conteo de choque tarifario. |
| **Juan Pablo Restrepo** | +20 años en Grupo EPM (nuevos negocios, transición energética) | *¿Cómo se integra esto con los canales reales de EPM (portafolio y app) sin ser solo otro dashboard?* | Conecta los 6 códigos oficiales del portafolio EPM (`EFICIENCIA`, `SOLAR`, `SOLAR_COMUNITARIA`, `SOLAR_BATERIAS`, `EPM_A_TU_PUERTA`, `PREPAGO`) + 2 propuestas basadas en datos (`CONTROL_REACTIVA` CREG 015/2018 y `ESCUDO_TARIFARIO`), y exporta `campana_notificaciones_app.csv` programado 1h antes del pico personal de cada hogar. |
| **Juan Pablo Restrepo** | Escalabilidad empresarial | *¿Qué pasa cuando escalan de 22 hogares a 2,9 millones de clientes de EPM?* | El motor analítico está escrito en **Polars** (`LazyFrame` + `scan_parquet`) en un solo pase, empaquetado en Docker + FastAPI OpenAPI tipado; la cohorte de `250.000` hogares (`~8,5 %` de base EPM) es solo un parámetro de configuración y la Fase 2 conecta un SLM on-premise directamente a esos endpoints. |
| **Sebastián Salazar** | Economista, ciencia de datos aplicado a innovación | *¿Por qué su `ROC-AUC` de mora es `0,693` y no `0,95`? ¿Están seguros de no tener data leakage?* | Precisamente porque **eliminamos toda fuga temporal**. Usamos `GroupKFold` de 5 particiones por hogar (`bill_scale` calculado dentro de cada fold de entrenamiento, facturas maduras `days_overdue > 5` y exclusión de `"Cancelada"` sin soporte), por eso reportamos `0,693 ROC-AUC` y `0,609 PR-AUC` honestos sobre `n=22` hogares reales, acompañados de BH-FDR y diseño causal RCT + Diferencias en Diferencias para campo. |
| **Sebastián Salazar** | Metodología e inferencia | *¿Cómo garantizan que el ICE no penalice a familias grandes ni mezcle cartera vencida?* | El ICE se normaliza por forma de curva (participación en punta, relación base/media, estabilidad MAD, calidad reactiva/voltaje), con sensibilidad Spearman verificada y correlación auditada frente a `monthly_kwh` y mora en `/epm/auditoria`. |
| **Karly Mariana Velásquez** | Ing. informática, ciencia de datos, privacidad y desarrollo | *¿Cómo aseguran el cumplimiento de la Sec. 13 sobre IA y datos reservados de EPM?* | 100 % ejecución local (`ADR-0004`): `data/raw/`, `data/processed/` y `outputs/` están en `.gitignore` y `.dockerignore`; las fuentes tipográficas son offline (`@fontsource`); el explicador y campañas son deterministas sin LLMs cloud; la API bloquea con `403 Forbidden` cualquier artefacto `epm_real` si `DATASET_MODE=synthetic_demo`; y la Fase 2 IA corre estrictamente on-premise. |
| **Karly Mariana Velásquez** | Reproducibilidad y NILM | *¿Si un jurado clona el repo limpio sin datos de EPM, la app arranca o falla?* | Arranca limpio con `wsl docker compose up --build` en modo `synthetic_demo` con banner transparente, y al colocar los datos de EPM corre el pipeline reproducible (`energiq run`) más el notebook de 9 fases (`export_jury_notebook.py`, guardado con `0` outputs en Git). |

---

## Checklist Pre-Entrega (Cierre: Jueves 3 de diciembre, 10:00 a. m.)
- [ ] `dataset_mode` en **`epm_real`** al grabar el video local (nunca `synthetic_demo`).
- [ ] Backend (`:8000`) y Frontend (`:5173` o Docker `:8080`) arriba sin errores de consola.
- [ ] `outputs/tabla_ice_hogares.csv`, `outputs/portafolio.csv`, `outputs/escenarios_el_nino.csv` y `outputs/reporte_epm_jurados.html` regenerados y verificados.
- [ ] Video YouTube **<= 3:00 min** subido y enlace enviado antes de las **10:00 a. m.** del jueves 3 de diciembre.
