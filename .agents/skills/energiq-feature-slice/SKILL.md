---
name: energiq-feature-slice
description: Flujo de desarrollo vertical por bloque (Jhonatan Bloque A vs Julian Bloque B) con TDD y PRs con auto-merge.
---

# Vertical Feature Slice Workflow

1. Sincronizar antes de empezar: `git fetch origin && git rebase origin/main` y revisar `git log -n 10 --oneline`.
2. Verificar que la tarea pertenece a tu bloque (`bloque-a` Jhonatan `@JhonatanM2005` EQ-02..EQ-06, `bloque-b` Julian `@H3llz07` EQ-07..EQ-10).
3. Crear rama corta: `git checkout -b <type>/<dev>/<scope>-<slug> origin/main`.
4. Escribir primero el test en `tests/` (RED), implementar lo mínimo en `src/energiq/` -> `apps/api/` -> `apps/web/` (GREEN).
5. Mantener registros alfabéticos en `apps/api/main.py` y `apps/web/app/routes.ts`.
6. Si cambió algún esquema API, correr la skill `energiq-openapi-sync`.
7. Correr checks locales (`pytest`, `ruff`, `node --test`, `pnpm typecheck && build`), hacer commit convencional sin atribución IA y abrir PR con `Closes #<issue>`.
