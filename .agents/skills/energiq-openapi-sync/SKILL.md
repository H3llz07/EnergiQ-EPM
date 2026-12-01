---
name: energiq-openapi-sync
description: Sincronizar contratos FastAPI OpenAPI hacia TypeScript schema.d.ts y validar ausencia de deriva.
---

# Sincronización OpenAPI -> TypeScript

1. Editar esquemas únicamente en `apps/api/schemas.py` y routers en `apps/api/routers/`.
2. Exportar el contrato JSON sin levantar servidor:
   `uv run python scripts/export_openapi.py`
3. Regenerar tipos del frontend (cuando `apps/web/package.json` exista):
   `pnpm --dir apps/web run openapi:generate`
4. Verificar que no exista deriva:
   `node scripts/check_openapi_drift.mjs`
5. Nunca editar `apps/api/openapi.json` ni `apps/web/app/lib/api/schema.d.ts` manualmente.
