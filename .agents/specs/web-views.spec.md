# Spec: Vistas Web y Experiencia (`apps/web/`)

- Arquitectura SPA React Router v8 (`ssr: false`) con `clientLoader`s tipados (`Route.ComponentProps` / `Route.ErrorBoundaryProps`), cliente HTTP generado vía `openapi-fetch` + `openapi-typescript`, y tipografía `@fontsource/plus-jakarta-sans` empaquetada 100% offline.
- `/` (`landing.tsx`): 4 bandas narrativas EPM + preview 24h desde API + `TechnicalGuideModal` + guía local `/docs/energiq_resumen_proyecto.html`.
- `/ingresar` (`ingresar.tsx`): selector sin contraseña (`Modo EPM` -> `/epm`, `Modo Hogar` -> `/hogar/HH_0001` + chips rápidos).
- `/epm` (`epm._index.tsx`): 4 KPIs, histograma clicable + enlaces de filtro accesibles por teclado, riesgo tarifario aparte, segmentos y descarga CSV.
- `/epm/el-nino` (`epm.el-nino.tsx`): presets + 3 sliders `.epm-slider` + `ComposedChart` escalado con `sample_households` + desglose por segmentos + `"Descargar presets (CSV)"`.
- `/epm/clientes` (`epm.clients.tsx`): filtros bidireccionales con URL `searchParams` (preservando historial), manejo de `ice_score` nulo (`N/D`) y tabla paginada.
- `/epm/auditoria` (`epm.audit.tsx`): calidad AMI real + métricas OOF de `payment_model` + `avg_nilm_coherence` + sensibilidad Spearman `rho` + Silhouette + barrido `k`.
- `/hogar/:id` (`hogar.$id.tsx` modularizado en `components/household/`): `ErrorBoundary` `404`, `HouseholdCombobox` accesible por teclado, `IceSummaryCard` con `peer_group`, `PaymentHealthCard`, `HourlyCurveChart` + anomalías reales, `EndUsesTwoLayersCard` (2 capas / 5 señales), `ReliefPlanSimulator` con `key={household_id}` y `LocalExplainerPanel` con tabs navegables con flechas, `@media print` PDF y descarga JSON.
- Global: `DemoBanner` visible solo si `dataset_mode === "synthetic_demo"`; Header switcher 1-clic `Modo EPM <-> Modo Hogar` preservando `pathname + search`.
