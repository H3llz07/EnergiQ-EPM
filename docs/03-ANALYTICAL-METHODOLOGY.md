# 03 — Metodología Analítica

## 1. ICE Híbrido Relativo a Pares (`0–100`)
- **Subíndices:** `curva_punta` (35%), `estabilidad` (25%: volatilidad diaria entre jornadas + tasa de anomalías MAD), `carga_base` (25%), `calidad_electrica` (15%, opcional).
- **Estratificación por pares e invarianza al tamaño:** si `customers` aporta `stratum` con `>= 15` hogares suficientes, la winsorización P5–P95 se realiza dentro de cada estrato (`peer_group = "Estrato X"`), con fallback explícito a `"Portafolio global"`. Hogares con cobertura insuficiente (`<72h` o `0 kWh`) reciben `ice_score = null`.
- **Renormalización automática:** si faltan `reactive_kwh`/`voltage_v`, `calidad_electrica` se desactiva y los pesos activos se renormalizan a `1.0`, registrándolo en `audit_metrics.json`.
- **Sensibilidad:** correlación de rangos Spearman ($\rho$), cambio de posición y acuerdo Top-20 comparando pesos Base vs. Pesos Iguales vs. Entropía/Varianza.

## 2. Salud de Pago Supervisada y Riesgo Tarifario (Eje Independiente)
- **Separación estricta:** evaluado por separado del ICE usando facturación (`billing`), notificaciones (`notifications`) y forma horaria. Nunca penaliza el puntaje ICE.
- **Sin fuga temporal y calibrado OOF:** cuando `billing` tiene `>= 2` periodos, los predictores se toman de `t-1` para predecir mora en el último periodo `t` (`model_mode = "prospective_lag"`). Se entrena `LogisticRegression + CalibratedClassifierCV(method="sigmoid")` evaluando `roc_auc`, `pr_auc`, `brier_score` y probabilidades finales exclusivamente *out-of-fold*, exportando sus parámetros a `payment_model.json` (NumPy puro, sin `pickle`).

## 3. Segmentación y Anomalías
- **Segmentación:** K-Means balanceado 50/50 (bloques diurnos + 2 ejes PCA vs. 5 indicadores de forma/anomalía) + guardrails interpretables y barrido Silhouette `k ∈ {3, 4, 5}`, con fallback determinista para cohortes `< 4`.
- **Anomalías:** Z-score robusto por `(household_id, is_weekend, hour)` (diferenciando laboral vs. fin de semana, con fallback IQR/std para medidores cuantizados), persistido en `anomaly_events.parquet`.

## 4. Usos Finales en 2 Capas Estrictas (5 Señales NILM)
- **Capa 1 (AMI Medido 24h):** desglose horario exacto sobre todas las 24 horas (*Carga base*, *Bloque diurno*, *Pico vespertino-nocturno 18–23*, *Componente reactiva/picos* calculada únicamente desde medición real sin piso artificial) sumando `100.0%`, más coherencia L1 agnóstica de horarios fijos.
- **Capa 2 (Proxy Orientativo):** bandas porcentuales y COP orientativos para 5 señales (incluyendo `paneles_solares` alimentada por `active_kwh < 0` y/o `export_kwh`), siempre etiquetados *"Estimación orientativa sin submedición"*.

## 5. Ofertas, Simulador El Niño y Afirmaciones Prohibidas
- **Recomendaciones (`<= 3`):** tarifa efectiva por hogar sensible a subsidios (`bill_amount_cop / monthly_kwh`), amortiguación por solapamiento y priorización de acciones sin costo para hogares vulnerables.
- **Unidades exactas El Niño:** `MW evitados = sum(kW_punta * shift * adopcion) / 1000`; `GWh ahorrados` integrados directamente sobre la reducción neta en ventana punta de la curva 24h (`35%` conservación neta y `65%` traslado a valle). El impacto tarifario y la protección ante mora se evalúan pasando los rasgos estresados por `payment_model.json`.
- **Límites de comunicación:** distinguir siempre *potencial simulado* de *ahorro observado*.
