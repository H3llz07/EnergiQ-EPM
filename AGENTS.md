# EnergiQ — Repository Contract

1. **Languages:** Code, identifiers, API routes, YAML keys, and Conventional Commits in **English** (NEVER include `Co-Authored-By` or AI attribution). User-facing UI, `docs/`, and GitHub Issues in **neutral professional Spanish**.
2. **Privacy ([Sec. 13](Terminos_y_condiciones_Hackaton_2026.md)):** `data/raw/` is gitignored and dockerignored. Zero external network calls or cloud LLMs on EPM data. Cloud deploy (Vercel/Render) serves `dataset_mode: "synthetic_demo"` only unless EPM explicitly authorizes otherwise.
3. **Strict Analytical Rules:**
   - ICE is peer-relative (`0–100`) with weight sensitivity (Spearman); never penalize household size or mix payment arrears into ICE.
   - Tariff Risk lives in a separate axis (`tariff_risk_score`).
   - End Uses strictly use 2 layers: Layer 1 (measured AMI blocks summing to 100%) feeds models/El Niño; Layer 2 (orientative proxy ranges) is labeled `"Estimación orientativa sin submedición"`.
   - Zero silent mock/random fallbacks in `apps/api/`; always propagate `dataset_mode`.
4. **Vertical Slice Ownership:**
   - **Block A — Jhonatan (`@JhonatanM2005`):** `EQ-02`–`EQ-06` (`apps/web/` shell, `ingestion/`, `features/`, `analytics/{ice,segmentation}.py`, `routers/{diagnostics,portfolio}.py`, web `/`, `/ingresar`, `/epm`, `/epm/clientes`, `/epm/auditoria`).
   - **Block B — Julian (`@H3llz07`):** `EQ-07`–`EQ-10` (`synthetic/`, `audit/`, `analytics/{tariff_risk,end_uses,recommendations,simulation,explainer}.py`, `routers/{el_nino,exports,households}.py`, web `/epm/el-nino`, `/hogar/:id`, notebook, Docker/Vercel/Render).
5. **Anti-Collision & Sync:**
   - Before every task: `git fetch origin && git rebase origin/main` and `git log -n 10 --oneline` (Engram is local per machine; Git + `schema.d.ts` are shared truth).
   - Keep registrations alphabetical in `apps/api/main.py` and `apps/web/app/routes.ts`.
   - Never hand-edit `apps/web/app/lib/api/schema.d.ts` or `apps/api/openapi.json`; regenerate via `scripts/export_openapi.py` and `pnpm --dir apps/web run openapi:generate`.
   - Read `.agents/context.md` and the scoped `AGENTS.md` before editing any layer.
