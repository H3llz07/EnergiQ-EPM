# Spec: ICE, Sensibilidad y Riesgo Tarifario

## ICE Híbrido (0–100)
- **Subíndices:**
  - `curva_punta` (peso base `0.35`): menor concentración en horas punta (`18:00–20:59` por defecto) y mejor factor de carga.
  - `estabilidad` (peso base `0.25`): menor tasa de anomalías MAD (diferenciada laboral/fin de semana, con fallback IQR/std) y menor **volatilidad diaria** entre jornadas (`volatility_cv`).
  - `carga_base` (peso base `0.25`): menor consumo residual nocturno (P10 de `00:00–05:00`) relativo al promedio del hogar.
  - `calidad_electrica` (peso base `0.15`, **opcional**): factor de potencia y estabilidad de voltaje respecto a tensión nominal por hogar. Si faltan `reactive_kwh`/`voltage_v`, desactivar y renormalizar pesos a `1.0`.
- **Estratificación e invarianza al tamaño:** Si `customers` aporta `stratum` con `>= 15` hogares suficientes, la normalización P5–P95 es por estrato (`peer_group`), con fallback a `"Portafolio global"`. Hogares con cobertura insuficiente reciben `ice_score = null`.
- **Sensibilidad:** Comparar ranking Base vs. Pesos Iguales vs. Entropía/Varianza reportando correlación de rangos Spearman ($\rho$), desplazamiento medio y acuerdo Top-20.

## Salud de Pago Supervisada y Riesgo Tarifario (Eje Separado)
- Nunca entra al cálculo del ICE.
- Modelo supervisado (`LogisticRegression + CalibratedSigmoid` OOF) con rezagos `t-1 -> t` (`prospective_lag`) cuando hay `>= 2` periodos de facturación, incorporando señales de `notifications` y exportando `payment_model.json`.
- Salidas por hogar: `tariff_risk_score` (`0–100`), `tariff_risk_level` (`bajo|medio|alto`), `delinquency_probability`, `risk_drivers_json`, `projected_bill_increase_cop`.
