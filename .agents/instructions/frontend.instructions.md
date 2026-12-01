# Frontend Layer Instructions (`apps/web/`)

- **Tooling:** `pnpm --dir apps/web ...`, React 19, React Router v8 Framework Mode (`ssr: false`), Vite 7+, Tailwind CSS v4, Recharts 3, TypeScript (`strict: true`).
- **API consumption:** Import types exclusively from `app/lib/api/schema.d.ts` (generated) through `app/lib/api/client.ts`. Never hand-edit `schema.d.ts`.
- **EnergiQ-Design fidelity:** Preserve EPM tokens (`#007934`, `#008F4C`, `#1F5E43`, `#2E7D5F`, `#F2C94C`), `.epm-slider`, and `@media print` A4 rules. Never import Figma Make plugins (`figma*`) or synchronous mock datasets.
- **Fixes enforced over prototype:**
  1. `DemoBanner` reflects backend `dataset_mode === "synthetic_demo"` dynamically.
  2. `AppShell` uses responsive flex layout without hardcoded `h-[calc(100vh-33px)]`.
  3. `HouseholdDetail` uses searchable `HouseholdCombobox` instead of a flat `<select>`.
  4. `EpmClients` keeps two-way URL `searchParams` sync.
  5. `EpmAudit` evaluates Spearman `rho` dynamically instead of hardcoding `> 0,95`.
  6. Peak `ReferenceArea` matches `peak_hours` returned by the backend.
- **Accessibility & Language:** Spanish UI (`lang="es"`), `ErrorBoundary` on `/hogar/:id` (`404`), focus trap + `Escape` on modals, `aria-controls` on explainer tabs.
