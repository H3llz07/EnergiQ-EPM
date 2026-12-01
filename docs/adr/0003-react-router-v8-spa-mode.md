# ADR-0003 — React Router v8 Framework Mode (`ssr: false`) + `pnpm` + Recharts 3

- **Estado:** Aceptada
- **Decisión:** Portar `EnergiQ-Design` limpiamente a React Router v8 Framework Mode con `ssr: false`, gestionado con `pnpm` y conservando Recharts 3.
- **Consecuencia:** Se mantiene el diseño aprobado con rutas tipadas, `clientLoader`, `ErrorBoundary` por ruta y build estático trivial para Vercel y Docker Nginx sin un servidor Node SSR adicional.
