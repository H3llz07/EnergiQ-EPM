# Spec: Usos Finales (2 Capas) y Portafolio de Ofertas (kWh/COP)

## Capa 1 — AMI Medida (100% exacta sobre lectura horaria 24h)
- Bloques horarios observables sobre todas las 24 horas (incluyendo `21:00–23:59`): `carga_base_pct`, `bloque_diurno_pct`, `pico_nocturno_pct`, `componente_reactiva_o_picos_pct` (calculada únicamente desde medición real, sin piso artificial).
- Para hogares con `coverage_status == "sufficient"`, la suma de Capa 1 es `100.0%`, acompañada de `coherence_score` agnóstico de horarios fijos.
- Única capa autorizada para alimentar ICE, segmentación y simulación El Niño.

## Capa 2 — Proxies Orientativos por Rangos (5 Señales NILM)
- Mapea bloques de Capa 1 y señales de exportación solar (`active_kwh < 0` / `export_kwh`), picos cortos y reactiva a familias residenciales (`configs/end_use_proxies.yaml`).
- Cada categoría retorna `{key, label, min_pct, max_pct, estimated_cop_min, estimated_cop_max, signal_status, is_orientative_proxy: true}`.
- Prohibido mostrar cifras puntuales de electrodomésticos sin submedición.

## Portafolio de Ofertas (`<= 3` por hogar)
- Reglas vectorizadas sobre `configs/offers_catalog.yaml` usando tarifa efectiva por hogar sensible a subsidios (`bill_amount_cop / monthly_kwh`) y amortiguación por solapamiento.
- En fallback para hogares vulnerables se priorizan acciones sin costo (`estimated_cost_cop == 0`).
- Cada recomendación cuantifica `saving_kwh_month`, `saving_cop_month`, `peak_reduction_kw`, `rule_reason`, `trigger_signal`, `trigger_signal_label`, `projected_ice_delta`.
