## Resumen
- Closes #

## Bloque / Alcance
- [ ] Bloque A — Jhonatan (`@JhonatanM2005`)
- [ ] Bloque B — Julian (`@H3llz07`)

## Checklist Pre-Merge
- [ ] Rebase limpio contra `origin/main` (`git fetch origin && git rebase origin/main`)
- [ ] Pruebas locales pasando (`uv run pytest -v`, `uv run ruff check src apps tests`, `node --test .agents/hooks/repo-rules.test.mjs`)
- [ ] Si cambiaron contratos API: `uv run python scripts/export_openapi.py` + `node scripts/check_openapi_drift.mjs`
- [ ] Cero datos reales en `data/raw/`, cero fallbacks fabricados y cero atribución IA en commits
