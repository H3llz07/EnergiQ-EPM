import type { ReactNode } from "react";
import "@fontsource/plus-jakarta-sans/400.css";
import "@fontsource/plus-jakarta-sans/500.css";
import "@fontsource/plus-jakarta-sans/600.css";
import "@fontsource/plus-jakarta-sans/700.css";
import "@fontsource/plus-jakarta-sans/800.css";
import {
  isRouteErrorResponse,
  Link,
  Links,
  Meta,
  Outlet,
  Scripts,
  ScrollRestoration,
} from "react-router";
import type { Route } from "./+types/root";
import { EnergyGridIntro } from "~/components/EnergyGridIntro";
import { MotionProviders } from "~/components/MotionProviders";
import { AppStateProvider, useAppState } from "~/context/AppStateContext";
import { apiClient, type DataStatusResponse } from "~/lib/api/client";
import "./app.css";

export const links: Route.LinksFunction = () => [
  { rel: "icon", href: "/favicon.ico", sizes: "any" },
];

export async function clientLoader({ request }: Route.ClientLoaderArgs): Promise<{
  dataStatus: DataStatusResponse | null;
  error: string | null;
}> {
  try {
    const dataStatus = await apiClient.getDataStatus(request.signal);
    return { dataStatus, error: null };
  } catch (err) {
    return {
      dataStatus: null,
      error: err instanceof Error ? err.message : "No fue posible consultar el estado del dataset.",
    };
  }
}

export function shouldRevalidate() {
  return false;
}

export function Layout({ children }: { children: ReactNode }) {
  return (
    <html lang="es">
      <head>
        <meta charSet="utf-8" />
        <meta name="viewport" content="width=device-width, initial-scale=1" />
        <title>EnergiQ — Del Medidor a la Acción</title>
        <Meta />
        <Links />
      </head>
      <body>
        {children}
        <ScrollRestoration />
        <Scripts />
      </body>
    </html>
  );
}

function AppViewport() {
  const { introReplayTick } = useAppState();
  return (
    <>
      <EnergyGridIntro replayTick={introReplayTick} />
      <Outlet />
    </>
  );
}

export default function App({ loaderData }: Route.ComponentProps) {
  return (
    <MotionProviders>
      <AppStateProvider
        initialDataStatus={loaderData.dataStatus}
        initialDataStatusError={loaderData.error}
      >
        <AppViewport />
      </AppStateProvider>
    </MotionProviders>
  );
}

export function HydrateFallback() {
  return (
    <div className="min-h-screen flex items-center justify-center bg-canvas text-ink px-4">
      <div className="max-w-sm rounded-2xl border border-border-epm bg-surface px-6 py-5 shadow-[var(--shadow-card)] text-center space-y-2.5">
        <div
          aria-hidden="true"
          className="size-5 animate-spin rounded-full border-2 border-epm-primary/25 border-t-epm-primary mx-auto"
        />
        <p className="text-sm font-semibold text-ink">Cargando EnergiQ…</p>
        <p className="text-xs text-ink-muted leading-relaxed">
          Conectando con el motor analítico (si el servidor demo estuvo inactivo, puede tardar hasta
          45 segundos en iniciar).
        </p>
      </div>
    </div>
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  let heading = "Ocurrió un error inesperado";
  let description = "No fue posible cargar la vista solicitada. Puedes regresar al inicio.";

  if (isRouteErrorResponse(error)) {
    if (error.status === 404) {
      heading = "Página no encontrada (404)";
      description = "La ruta solicitada no existe dentro de EnergiQ.";
    } else {
      heading = `Error ${error.status}`;
      description = error.statusText || description;
    }
  } else if (import.meta.env.DEV && error instanceof Error) {
    description = error.message;
  }

  return (
    <main className="min-h-screen flex items-center justify-center bg-canvas px-4 py-12">
      <div className="max-w-md w-full rounded-2xl border border-border-epm bg-surface p-6 sm:p-8 shadow-[var(--shadow-card)] space-y-4">
        <span className="inline-flex items-center rounded-full border border-risk-high-border bg-risk-high-bg px-3 py-1 text-xs font-semibold text-risk-high">
          EnergiQ · Aviso de navegación
        </span>
        <h1 className="text-xl font-bold text-ink">{heading}</h1>
        <p className="text-sm text-ink-muted">{description}</p>
        <div className="pt-2 flex flex-wrap gap-3">
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="inline-flex items-center justify-center rounded-xl bg-epm-primary px-4 py-2 text-sm font-semibold text-white hover:bg-epm-deep transition-colors cursor-pointer"
          >
            Reintentar conexión
          </button>
          <Link
            to="/"
            className="inline-flex items-center justify-center rounded-xl border border-border-epm bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-subtle transition-colors"
          >
            Volver al inicio
          </Link>
          <Link
            to="/epm"
            className="inline-flex items-center justify-center rounded-xl border border-border-epm bg-surface px-4 py-2 text-sm font-semibold text-ink hover:bg-subtle transition-colors"
          >
            Ir al panel EPM
          </Link>
        </div>
      </div>
    </main>
  );
}
