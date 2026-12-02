# 03 — Metodología Analítica

## 1. Ingesta, Homologación y Auditoría (`Cancelada` + Facturas ↔ AMI)
- **Política híbrida de estados `"Cancelada"` (`loader.py`):** se retienen facturas con pago comprobado y se descartan registros `"Cancelada"` sin soporte de pago o duplicados frente a un comprobante válido del mismo ciclo (en `epm_real`: `345` filas brutas → `321` retenidas y `24` excluidas, con fecha de corte efectiva `2026-09-14`).
- **Conciliación mensual `facturas ↔ AMI` (`profiler.py`):** sobre `321` ciclos con cobertura mínima (`>=480 h` AMI), la mediana del cociente `kWh facturado / kWh AMI` es `0.995` (RIC `0.923–1.065`; las diferencias responden a fecha móvil de corte de lectura).

## 2. ICE Híbrido Relativo a Pares (`0–100`) y Espectro 24h
- **Subíndices:** `curva_punta` (35%), `estabilidad` (25%: volatilidad diaria + tasa de anomalías MAD), `carga_base` (25%), `calidad_electrica` (15%, opcional). En `curva_punta`, además de la ventana punta SIN (`18:00–20:59`), se calcula el espectro completo 24h (`personal_peak_hour`, `personal_peak_kw`, `peak_regime`). En `epm_real`, **18 de 22 hogares** tienen su hora pico personal fuera de `18:00–20:59`.
- **Estratificación e invarianza:** winsorización P5–P95 y suavizado estadístico sin castigar tamaño del hogar. Cuando `customers` no aporta `stratum` (como ocurre en `epm_real` por privacidad Sec. 13), hace fallback explícito a `"Portafolio global"`. Hogares `<72h` o `0 kWh` reciben `ice_score = null`.
- **Sensibilidad:** correlación Spearman ($\rho$), desplazamiento medio de rango y acuerdo Top-20 comparando pesos Base vs. Iguales vs. Entropía/Varianza.

## 3. Salud de Pago Supervisada y Riesgo Tarifario (Eje Independiente sin Fuga)
- **Separación estricta:** nunca penaliza el ICE. Modela la probabilidad de mora (`days_overdue > 5` sobre facturas maduras + `dias_mora.csv`) junto con la exposición económica al alza tarifaria y la cartera en riesgo (`mora_cop_at_risk`).
- **Validación `panel_oof_groupkfold` sin data leakage:** entrenamiento con **GroupKFold de 5 particiones por hogar** (`LogisticRegression` L2 monotónica + calibración sigmoide *out-of-fold*, exportado a `payment_model.json` en NumPy puro sin `pickle`). La normalización de `bill_scale` se calcula estrictamente dentro de cada partición de entrenamiento para evitar fuga global de escala (`ROC-AUC = 0.638`, `PR-AUC = 0.494`, `Brier = 0.235`, `13/22` hogares en riesgo alto y `$1,780,176 COP/mes` bajo choque en `epm_real`).

## 4. Segmentación 6D, Anomalías MAD y Meta CREG 101 120 de 2026
- **Segmentación:** K-Means sobre matriz 6D balanceada incorporando variables de espectro 24h + barrido Silhouette `k ∈ {3, 4, 5}` con umbral de soporte mínimo por clúster (`active_k = 4` en `epm_real`).
- **Anomalías:** Z-score robusto (MAD con fallback IQR/std en medidores cuantizados) por `(household_id, is_weekend, hour)` filtrando jitter solar de baja magnitud, persistido en `anomaly_events.parquet`.
- **Meta y bandas CREG 101 120 / 126 / 142 de 2026:** compara consumo diario reciente vs. meta histórica 12m por hogar: `credito_lt_90` (`<90%`: 2/22 hogares), `neutral_90_110` (`90–110%`: 17/22) y `recargo_gt_110` (`>110%`: 3/22 hogares expuestos a recargo `+30%` / factor `1.30`), aplicando exención regulatoria automática cuando el hogar adopta o opera en modalidad `PREPAGO`.

## 5. Usos Finales en 2 Capas, Puente NILM → Portafolio EPM (6+2) y El Niño
- **Capa 1 (Medido AMI 24h = `100%`) y Capa 2 (5 señales NILM orientativas):** desglose mensual en `%`, `kWh` y `COP` (coherencia promedio `0.833` en `epm_real`), etiquetado como *"Estimación orientativa sin submedición"*.
- **Puente NILM → Ofertas EPM:** cada recomendación (`<= 3/hogar`, `66` totales en `epm_real`, `1,109.6 kWh/mes`, `$868,257 COP/mes`) enlaza explícitamente una de las 5 llaves en `configs/end_use_proxies.yaml` (`linked_nilm_signal_key`), incluyendo señal térmica corta para duchas (`ducha_picos_cortos`), umbral económico `130 kWh/techo` en `SOLAR` y exención `PREPAGO`.
- **Simulador El Niño sin doble conteo (`simulation.py`):** evalúa `stressed_score = clip(stressed_probs * 70 + stressed_vuln * 0.30, 0, 100)`, físico `65%` traslado a valle / `35%` conservación neta, IC 90% bootstrap, valoración económica usando tarifa efectiva real por hogar (`sample_saved_cop`, `cohort_saved_cop`) y recargos CREG 101 120 evitados (`creg_surcharge_cop_avoided`). Distinguir siempre *potencial técnico simulado* de *ahorro observado*.

## 6. Diseño de Piloto M&V (IPMVP Opción C / RCT + DiD) y Fuentes Citadas (2022–2026)
- **Piloto M&V:** protocolo **IPMVP Opción C** (medición agregada en medidor principal AMI) mediante experimento aleatorio controlado con estimador **Diferencias en Diferencias (DiD)** y ajuste climático (CDD/HDD), estratificado por consumo mensual, régimen pico 24h y riesgo tarifario durante **3–6 meses**. Con el coeficiente de variación de punta observado ($\text{CV} = 0.17$), $\alpha = 0.05$, potencia del `80%` y ajuste del `15%` por atrición, el tamaño requerido total (tratamiento + control) es `432` hogares (MDE `5%`), `170` hogares (MDE `8%`) o `110` hogares (MDE `10%`).
- **Marco documental citado:** Resoluciones CREG `101 120 / 101 126 / 101 142 de 2026`, `101 072 de 2025`, `101 001 de 2022`, `174 de 2021` y `015 de 2018`; Pliegos de Tarifas EPM Antioquia `2026` e Informe de Gestión EPM `2024–2025`; Informes de Operación del SIN XM `2024–2025`; PAI-PROURE `2022–2030` y BEU UPME; y evaluaciones de Demand Response residencial (The Brattle Group & LBNL `2024–2025`), consultados el `2026-12-02`.
