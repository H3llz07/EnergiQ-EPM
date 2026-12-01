# 04 — Sistema de Diseño (`EnergiQ-Design`)

## 1. Paleta Institucional EPM (Light-Only, WCAG AA)
- Canvas: `#F7F9F8` · Superficie: `#FFFFFF` · Sutil: `#EFF4F1` · Borde: `#DCE4E0`
- Verde EPM primario (texto/acciones sobre blanco): `#007934` · Marca: `#008F4C` · Profundo: `#1F5E43` · Medio: `#2E7D5F`
- Pico / El Niño (Dorado): `#E5B82E` / `#F2C94C`
- Riesgo Alto: `#C94A38` · Riesgo Medio: `#A86400`
- Tipografía: `Plus Jakarta Sans` + `.tabular-nums` para cifras comparables.

## 2. Reglas de Componentes e Impresión
- **Sliders:** estilos `.epm-slider`, `.epm-slider-gold`, `.epm-slider-risk`.
- **Banner sintético:** `DemoBanner` visible en toda la app únicamente cuando `dataset_mode === "synthetic_demo"`.
- **Navegación dual:** entrada pública `/` y `/ingresar` sin contraseña + switcher de 1 clic en Header (`Modo EPM ↔ Modo Hogar`).
- **Ficha PDF:** CSS `@media print` A4 (`.no-print`, `.print-only`, `.print-break-avoid`, `.print-full-width`) invocando `window.print()` desde `/hogar/:id`.
