# Guía de Contribución

Gracias por tu interés en contribuir a **EnergiQ**. Antes de proponer cambios, revisa el contrato del repositorio en [AGENTS.md](AGENTS.md) y la guía de arranque en [QUICKGUIDE.md](QUICKGUIDE.md).

## Requisitos locales

- Python `3.12` gestionado con `uv` (`>= 0.12`)
- Node.js `>= 22.22` y `pnpm`

## Flujo de trabajo

1. Sincroniza tu rama con `main` antes de iniciar:
   ```bash
   git fetch origin && git rebase origin/main
   ```
2. Crea una rama descriptiva y usa **Conventional Commits** en inglés (por ejemplo: `feat(analytics): ...`, `fix(web): ...`), sin incluir atribución de IA ni `Co-Authored-By`.
3. Completa la plantilla de Pull Request en [.github/pull_request_template.md](.github/pull_request_template.md).
4. Si modificas rutas o esquemas de FastAPI, regenera los contratos OpenAPI y tipos TypeScript en lugar de editarlos manualmente:
   ```bash
   uv run python scripts/export_openapi.py
   pnpm --dir apps/web run openapi:generate
   ```

## Verificaciones obligatorias antes de hacer merge

```bash
node --test .agents/hooks/repo-rules.test.mjs
uv run pytest -v
uv run ruff check src apps tests scripts
node scripts/check_openapi_drift.mjs
pnpm --dir apps/web run typecheck
pnpm --dir apps/web run test
pnpm --dir apps/web run build
```

## Reglas esenciales

- Nunca subas datos reales a `data/raw/` ni a archivos versionados.
- Mantén el código, identificadores y rutas API en **inglés**; la interfaz de usuario, documentación y *issues* en **español profesional neutro**.
- Respeta la separación de ejes analíticos (ICE vs. `tariff_risk_score`, Capa 1 medida vs. Capa 2 orientativa en usos finales) y propaga siempre `dataset_mode`.
