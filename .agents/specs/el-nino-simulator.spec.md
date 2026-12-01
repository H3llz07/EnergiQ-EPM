# Spec: Simulador El Niño y Simulador Personal del Hogar

## Simulador Cartera El Niño (`POST /api/portfolio/el-nino/simulate`)
- Entradas: `preset` (`conservador|base|ambicioso|personalizado`), `adoption_rate` (`[0.0, 1.0]`), `peak_shift_pct` (`[0.0, 1.0]`), `tariff_increase_pct` (`[0.0, 1.0]`), `horizon_months` (`>= 1`).
- Fórmulas exactas:
  - `avoided_peak_mw = sum(household_peak_kw * peak_shift_pct * adoption_rate) / 1000.0`
  - `saved_gwh = (daily_net_peak_saved_kwh * 30.0 * horizon_months) / 1_000_000.0`, consistente con el área neta `baseline_kw - flexible_kw` de la curva 24h (`35%` conservación neta y `65%` reasignación a valle).
  - Escalamiento explícito a cohorte configurada (`cohort_scale_households`) reportando `sample_households`, muestra, proyección cohorte, `protected_households_from_mora`, `equivalent_peak_homes` y `segment_contributions`.
  - `projected_high_risk_households` y protección ante mora evaluados pasando los rasgos estresados por `payment_model.json`.

## Simulador Personal Hogar (`POST /api/households/{id}/simulate`)
- Recibe `selected_offer_ids`. Calcula `saving_kwh_month`, `saving_cop_month`, `new_estimated_bill_cop`, `peak_reduction_kw`, `collective_mw_if_adopted` (usando `cohort_scale_households` de configuración), `projected_ice_score` y `projected_delinquency_probability` (vía `payment_model.json`) sin mutar estado persistido.
