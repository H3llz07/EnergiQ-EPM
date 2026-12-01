# ADR-0002 — Núcleo Único Compartido (`src/energiq/`) y Notebook Reproducible

- **Estado:** Aceptada
- **Decisión:** `notebooks/energiq_reproducible.ipynb` y `apps/api/` importan directamente las funciones de `src/energiq/`.
- **Consecuencia:** Cero duplicación entre el notebook entregable y el dashboard web; evita desincronizaciones y bugs de parseo como CSV `;` con coma decimal.
