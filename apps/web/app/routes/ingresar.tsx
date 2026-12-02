import { ArrowLeft, ArrowRight, Building2, Check, Home } from "lucide-react";
import { m } from "motion/react";
import { Link, useNavigate } from "react-router";
import { BrandLogo } from "~/components/BrandLogo";
import { DemoBanner } from "~/components/DemoBanner";
import { useAppState } from "~/context/AppStateContext";
import { apiClient, type HouseholdSummaryItem } from "~/lib/api/client";
import { EASE_EXECUTIVE } from "~/lib/motion";
import type { Route } from "./+types/ingresar";

const FALLBACK_QUICK_IDS = [
  { id: "HH_0001", label: "HH_0001" },
  { id: "HH_0002", label: "HH_0002" },
  { id: "HH_0003", label: "HH_0003" },
];

export async function clientLoader({
  request,
}: Route.ClientLoaderArgs): Promise<HouseholdSummaryItem[]> {
  try {
    const res = await apiClient.getPortfolioHouseholds(
      { page: 1, page_size: 3, sort_by: "household_id", sort_dir: "asc" },
      request.signal,
    );
    return res.items;
  } catch {
    return [];
  }
}

export default function IngresarRoute({ loaderData }: Route.ComponentProps) {
  const navigate = useNavigate();
  const { dataStatus, setLastHouseholdId } = useAppState();
  const quickHouseholds = loaderData;
  const primaryHouseholdId =
    quickHouseholds[0]?.household_id ?? dataStatus?.default_household_id ?? "";

  const enterHousehold = (id: string) => {
    setLastHouseholdId(id);
    navigate(`/hogar/${encodeURIComponent(id)}`);
  };

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <DemoBanner />

      <header className="w-full bg-surface border-b border-border-epm">
        <div className="max-w-5xl mx-auto px-4 sm:px-6 h-16 flex items-center justify-between gap-4">
          <Link to="/" aria-label="Volver a portada EnergiQ">
            <BrandLogo />
          </Link>
          <Link
            to="/"
            className="inline-flex items-center gap-1.5 text-sm font-medium text-ink-muted hover:text-ink transition-colors"
          >
            <ArrowLeft className="size-4" strokeWidth={1.9} aria-hidden="true" />
            <span>Volver al inicio</span>
          </Link>
        </div>
      </header>

      <main className="flex-1 flex items-center justify-center px-4 sm:px-6 py-12 sm:py-16">
        <div className="max-w-4xl w-full space-y-8">
          <div className="max-w-2xl space-y-2">
            <h1 className="text-2xl sm:text-3xl font-bold text-ink">
              Selecciona el perfil para ingresar en 1 clic
            </h1>
            <p className="text-sm sm:text-base text-ink-muted">
              Acceso inmediato sin contraseña. Una vez dentro podrás alternar en vivo entre{" "}
              <strong className="font-semibold text-ink">Modo EPM</strong> y{" "}
              <strong className="font-semibold text-ink">Modo Hogar</strong> desde el encabezado.
            </p>
          </div>

          <div className="grid md:grid-cols-2 gap-6">
            <m.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, ease: EASE_EXECUTIVE }}
              className="rounded-2xl border border-border-epm bg-surface p-6 sm:p-7 flex flex-col justify-between gap-6 shadow-[var(--shadow-card)] hover:border-epm-mid transition-colors duration-150"
            >
              <div className="space-y-4">
                <div className="size-12 rounded-xl bg-epm-deep text-white flex items-center justify-center">
                  <Building2 className="size-6" strokeWidth={1.85} aria-hidden="true" />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-ink">Modo EPM</h2>
                  <p className="text-sm font-medium text-epm-mid mt-0.5">
                    Analista / Gestor de Cartera Residencial
                  </p>
                </div>
                <p className="text-sm text-ink-muted leading-relaxed">
                  Visión consolidada de hogares AMI, distribución del ICE, priorización por riesgo
                  tarifario separado y simulador interactivo ante El Niño.
                </p>
                <ul className="space-y-2 text-sm text-ink">
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>Resumen ejecutivo, histograma ICE y descarga CSV</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>Simulador El Niño en MW evitados y GWh ahorrados</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>Cartera prioritaria y auditoría Spearman / Silhouette</span>
                  </li>
                </ul>
              </div>

              <div className="space-y-3">
                <Link
                  to="/epm"
                  className="w-full inline-flex items-center justify-center gap-2 ps-5 pe-4 py-3 rounded-full bg-epm-primary text-white text-sm font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
                >
                  <span>Entrar a Modo EPM</span>
                  <ArrowRight className="size-4" strokeWidth={2} aria-hidden="true" />
                </Link>

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <span className="text-xs text-ink-muted me-1">Atajos EPM:</span>
                  <Link
                    to="/epm/el-nino"
                    className="text-xs font-medium px-2.5 py-1 rounded-full bg-canvas border border-border-epm text-ink-muted hover:text-ink hover:border-epm-mid transition-colors"
                  >
                    Simulador El Niño
                  </Link>
                  <Link
                    to="/epm/clientes"
                    className="text-xs font-medium px-2.5 py-1 rounded-full bg-canvas border border-border-epm text-ink-muted hover:text-ink hover:border-epm-mid transition-colors"
                  >
                    Cartera Prioritaria
                  </Link>
                  <Link
                    to="/epm/auditoria"
                    className="text-xs font-medium px-2.5 py-1 rounded-full bg-canvas border border-border-epm text-ink-muted hover:text-ink hover:border-epm-mid transition-colors"
                  >
                    Auditoría
                  </Link>
                </div>
              </div>
            </m.div>

            <m.div
              initial={{ opacity: 0, y: 12 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.35, delay: 0.08, ease: EASE_EXECUTIVE }}
              className="rounded-2xl border border-border-epm bg-surface p-6 sm:p-7 flex flex-col justify-between gap-6 shadow-[var(--shadow-card)] hover:border-epm-mid transition-colors duration-150"
            >
              <div className="space-y-4">
                <div className="size-12 rounded-xl bg-epm-tint text-epm-deep border border-[#CBE5D6] flex items-center justify-center">
                  <Home className="size-6" strokeWidth={1.85} aria-hidden="true" />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-ink">Modo Hogar</h2>
                  <p className="text-sm font-medium text-epm-mid mt-0.5">Cliente Residencial</p>
                </div>
                <p className="text-sm text-ink-muted leading-relaxed">
                  Diagnóstico comprensible de tu curva 24h, usos finales en 2 capas verificables,
                  simulador personal de ahorro en COP/mes y explicador narrativo local.
                </p>
                <ul className="space-y-2 text-sm text-ink">
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>ICE explicado en lenguaje humano + Riesgo Tarifario aparte</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>Simulador de acciones con cálculo inmediato en kWh y COP</span>
                  </li>
                  <li className="flex items-start gap-2">
                    <Check className="size-4 text-epm-brand shrink-0 mt-0.5" aria-hidden="true" />
                    <span>Explicador local con 4 preguntas clave y exportación PDF/JSON</span>
                  </li>
                </ul>
              </div>

              <div className="space-y-3">
                <button
                  type="button"
                  disabled={!primaryHouseholdId}
                  onClick={() => primaryHouseholdId && enterHousehold(primaryHouseholdId)}
                  className="w-full inline-flex items-center justify-center gap-2 ps-5 pe-4 py-3 rounded-full bg-epm-deep text-white text-sm font-semibold hover:bg-epm-primary transition-[transform,background-color] duration-150 ease-out active:scale-[0.96] disabled:opacity-50"
                >
                  <span>
                    {primaryHouseholdId
                      ? `Entrar a Modo Hogar (${primaryHouseholdId})`
                      : "Entrar a Modo Hogar"}
                  </span>
                  <ArrowRight className="size-4" strokeWidth={2} aria-hidden="true" />
                </button>

                <div className="flex flex-wrap items-center gap-1.5 pt-1">
                  <span className="text-xs text-ink-muted me-1">O elegir hogar:</span>
                  {quickHouseholds.length > 0
                    ? quickHouseholds.map((item) => (
                        <button
                          key={item.household_id}
                          type="button"
                          onClick={() => enterHousehold(item.household_id)}
                          className="text-xs font-medium px-2.5 py-1 rounded-full bg-canvas border border-border-epm text-ink-muted hover:text-ink hover:border-epm-mid transition-colors tabular-nums"
                        >
                          {item.household_id} · {item.segment_label}
                        </button>
                      ))
                    : FALLBACK_QUICK_IDS.map((item) => (
                        <button
                          key={item.id}
                          type="button"
                          onClick={() => enterHousehold(item.id)}
                          className="text-xs font-medium px-2.5 py-1 rounded-full bg-canvas border border-border-epm text-ink-muted hover:text-ink hover:border-epm-mid transition-colors tabular-nums"
                        >
                          {item.label}
                        </button>
                      ))}
                </div>
              </div>
            </m.div>
          </div>
        </div>
      </main>
    </div>
  );
}
