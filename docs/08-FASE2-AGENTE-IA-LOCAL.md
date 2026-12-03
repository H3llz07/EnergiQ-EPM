# 08 — Propuesta Fase 2: Copiloto IA On-Premise sobre OpenAPI (Sec. 13)

> **Estado:** Propuesta arquitectónica habilitada por diseño (Fase 2 de escalamiento en EPM).
> **Principio rector:** Cero envío de datos reservados a la nube ([Sec. 13](../Terminos_y_condiciones_Hackaton_2026.md), [ADR-0004](adr/0004-local-privacy-and-no-core-llm.md)) y cero alucinaciones numéricas.

---

## 1. Por qué hoy es determinista local y mañana es SLM On-Premise

En **EnergiQ v1** (entrega Hackatón 2026), la explicación en lenguaje natural (`explainer.py`) y la generación de campañas push (`campaigns.py`) operan mediante reglas 100 % deterministas locales. Esta decisión garantiza:

1. **Cero alucinaciones numéricas:** cada cifra (`ICE`, `kWh`, `COP`, banda `CREG 101 120`, `MW` y `m³` preservados) proviene directamente de los artefactos auditados en `src/energiq/`.
2. **Privacidad estricta (Sec. 13):** ni un solo registro AMI o factura sale hacia proveedores externos.
3. **Contratos listos para Fase 2:** la API FastAPI ya expone un esquema **OpenAPI tipado** (`apps/api/openapi.json`) sobre artefactos locales, por lo que conectar un agente conversacional dentro de la infraestructura de EPM no requiere reescribir la analítica.

---

## 2. Arquitectura Dual sobre un Mismo Motor (*Tool-Calling* Auditado)

```mermaid
flowchart LR
    U1["Analista / Gestor EPM\n(Modo EPM)"] --> Agent["Agente SLM On-Premise\n(Infraestructura EPM · Ollama/vLLM local)"]
    U2["Cliente Residencial\n(App EPM / WhatsApp oficial)"] --> Agent
    Agent -->|"Tool-calling tipado\n(solo JSON estructurado)"| API["FastAPI OpenAPI Local\n(apps/api/)"]
    API --> Core["src/energiq/\n(ICE · Mora · NILM · El Niño · Campañas)"]
    Core --> Guard["Guardrails:\n• Sin cálculo libre en LLM\n• Trazabilidad obligatoria a fuente\n• Bloqueo 403 en modo synthetic_demo"]
```

### Catálogo de 6 Herramientas Deterministas (ya existentes en `apps/api/`)

| Herramienta (`tool_name`) | Endpoint FastAPI respaldo | Uso en Modo EPM | Uso en Modo Hogar |
| :--- | :--- | :--- | :--- |
| `query_portfolio` | `GET /api/portfolio/households` | Filtrar cohortes (`$0`, `CREG >110%`, riesgo alto, ICE). | — |
| `inspect_household` | `GET /api/households/{id}` | Diagnóstico integral 24h, NILM 2 capas y drivers de mora. | Explicar curva horaria, pico personal y banda CREG. |
| `simulate_household_plan` | `POST /api/households/{id}/simulate` | Evaluar alivio neto sin doble conteo y Payback. | Simular cambio de acciones `$0` vs. financiables. |
| `simulate_el_nino` | `POST /api/portfolio/el-nino/simulate` | Proyectar `MW`, `GWh`, `m³` Guatapé y `tCO₂eq` UPME. | Mostrar aporte colectivo del hogar ante El Niño. |
| `build_app_campaign` | `GET /api/portfolio/campaign` | Programar envíos 1h antes del pico personal 24h. | Entregar recordatorio contextual antes del pico propio. |
| `export_campaign_csv` | `GET /api/exports/campaign.csv` | Descargar lote sanitizado para CRM / App EPM. | — |

---

## 3. Dos Experiencias de Alto Valor en EPM

1. **Copiloto Comercial y Analítico EPM (uso interno):**
   - Consultas en lenguaje natural sobre la cartera (*"Muéstrame hogares en recargo CREG >110% con riesgo alto y arma campaña de Energía Prepago inversión $0"*).
   - El SLM traduce la intención a parámetros tipados de `query_portfolio` y `build_app_campaign`, y presenta resultados con enlace directo a la cohorte y descarga CSV.
2. **Asesor Energético Conversacional del Hogar (App EPM / canales oficiales):**
   - Acompaña al cliente frente a alertas CREG 101 120 o alzas tarifarias (*"¿Qué apago hoy entre 18:00 y 22:00 para no pasar mi meta diaria?"*).
   - Nunca inventa kWh ni pesos: consulta `inspect_household` y `simulate_household_plan`, redacta la respuesta empática con lenguaje ciudadano y respeta los límites de Capa 2 NILM (*"estimación orientativa sin submedición"*).

---

## 4. Despliegue On-Premise y Métricas de Piloto (IPMVP Opción C)

- **Modelo sugerido on-premise:** SLM abierto cuantizado (`7B–8B` con soporte nativo de *tool-calling*, p. ej. `Qwen2.5-7B-Instruct` o `Llama-3.1-8B-Instruct`) alojado en servidor privado / VPC de EPM, sin acceso a internet saliente desde el entorno de datos AMI.
- **Evaluación causal junto al Piloto M&V:** comparar tasa de adopción de ofertas `$0`, reducción de recargos CREG `>110%` y descenso de días en mora entre brazo con **notificaciones programadas + copiloto** frente a grupo control en el diseño **IPMVP Opción C / DiD** (`110–432` hogares según MDE objetivo).
