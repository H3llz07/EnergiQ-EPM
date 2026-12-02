import { useState } from "react";
import {
  Activity,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  FileBarChart2,
  Gauge,
  RotateCcw,
  ShieldCheck,
  Sun,
  Zap,
} from "lucide-react";
import { m } from "motion/react";
import { Link } from "react-router";
import { EASE_EXECUTIVE, shouldAnimateCharts } from "~/lib/motion";
import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  Cell,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BrandLogo } from "~/components/BrandLogo";
import { DemoBanner } from "~/components/DemoBanner";
import { RiskBadge } from "~/components/RiskBadge";
import { TechnicalGuideModal } from "~/components/TechnicalGuideModal";
import { APP_LINKS } from "~/config/links";
import { useAppState } from "~/context/AppStateContext";
import {
  apiClient,
  type HouseholdDetailResponse,
  type HouseholdSummaryItem,
  type PortfolioSummaryResponse,
} from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE, getIceColor, getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatDec2, formatInt } from "~/lib/format";
import type { Route } from "./+types/landing";

const VALUE_PILLARS = [
  {
    icon: Gauge,
    title: "ICE explicable por hogar",
    description:
      "Índice de 0 a 100 construido con 4 subíndices horarios AMI relativos a pares, auditado con correlación Spearman y separado del riesgo tarifario.",
  },
  {
    icon: FileBarChart2,
    title: "Ficha accionable en kWh y COP",
    description:
      "Diagnóstico en dos capas (medido AMI 100% + rangos sin submedición), simulador personal y explicador narrativo determinista local.",
  },
  {
    icon: Sun,
    title: "Escenarios ante El Niño en MW y GWh",
    description:
      "Proyección de demanda agregada en ventana punta y análisis preventivo de hogares expuestos a incrementos tarifarios.",
  },
  {
    icon: ShieldCheck,
    title: "Transparencia y privacidad local",
    description:
      "Ejecución 100% local sin envío de datos EPM a terceros, exportación CSV/JSON/PDF y supuestos verificables en cada vista.",
  },
];

const FLOW_STEPS = [
  {
    step: "01",
    title: "Medidor AMI",
    subtitle: "Lectura horaria 24h y calidad eléctrica",
    description:
      "Ingesta adaptativa vía YAML con validación de cobertura temporal, control de anomalías MAD y separación estricta de lo medido.",
  },
  {
    step: "02",
    title: "Motor analítico trazable",
    subtitle: "Segmentación, ICE y sensibilidad tarifaria",
    description:
      "Clasificación en perfiles de comportamiento, cálculo del ICE con validación Silhouette/Spearman y evaluación preventiva independiente.",
  },
  {
    step: "03",
    title: "Acción en cartera y hogar",
    subtitle: "Priorización EPM y decisiones residenciales",
    description:
      "Simulación de flexibilidad ante El Niño en MW/GWh para EPM y acciones concretas en kWh/COP comprensibles para cada familia.",
  },
];

export async function clientLoader({ request }: Route.ClientLoaderArgs): Promise<{
  summary: PortfolioSummaryResponse | null;
  showcaseItem: HouseholdSummaryItem | null;
  showcaseDetail: HouseholdDetailResponse | null;
}> {
  try {
    const [summaryRes, listRes] = await Promise.all([
      apiClient.getPortfolioSummary(request.signal),
      apiClient.getPortfolioHouseholds({ page: 1, page_size: 1 }, request.signal),
    ]);
    const showcaseItem = listRes.items[0] ?? null;
    let showcaseDetail: HouseholdDetailResponse | null = null;
    if (showcaseItem) {
      try {
        showcaseDetail = await apiClient.getHouseholdDetail(
          showcaseItem.household_id,
          request.signal,
        );
      } catch {
        showcaseDetail = null;
      }
    }
    return { summary: summaryRes, showcaseItem, showcaseDetail };
  } catch {
    return { summary: null, showcaseItem: null, showcaseDetail: null };
  }
}

export default function LandingRoute({ loaderData }: Route.ComponentProps) {
  const [guideOpen, setGuideOpen] = useState(false);
  const { replayIntro } = useAppState();
  const { summary, showcaseItem, showcaseDetail } = loaderData;
  const { peakStartLabel, peakEndLabel } = getPeakWindowMeta(showcaseDetail?.peak_hours);

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <a
        href="#landing-main"
        className="visually-hidden fixed top-3 start-3 z-50 rounded-lg bg-epm-deep px-3 py-2 text-xs font-semibold text-white shadow-md"
      >
        Ir al contenido principal
      </a>

      <DemoBanner />

      <header className="w-full bg-surface/90 backdrop-blur-xs border-b border-border-epm sticky top-0 z-30">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 h-16 flex items-center justify-between gap-4">
          <Link to="/" aria-label="Inicio EnergiQ">
            <BrandLogo />
          </Link>
          <nav aria-label="Portada" className="flex items-center gap-2 sm:gap-3">
            <button
              type="button"
              onClick={() => setGuideOpen(true)}
              className="hidden sm:inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full text-sm font-medium text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150"
            >
              <BookOpen className="size-4" strokeWidth={1.8} aria-hidden="true" />
              <span>Guía técnica</span>
            </button>
            <Link
              to="/ingresar"
              className="inline-flex items-center gap-1.5 ps-4 pe-3.5 py-2 rounded-full bg-epm-primary text-white text-sm font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
            >
              <span>Explorar plataforma</span>
              <ArrowRight className="size-4" strokeWidth={2} aria-hidden="true" />
            </Link>
          </nav>
        </div>
      </header>

      <main id="landing-main" tabIndex={-1} className="flex-1 focus:outline-none">
        <section className="border-b border-border-epm bg-surface">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-14">
            <div className="grid lg:grid-cols-12 gap-10 lg:gap-12 items-center">
              <div className="lg:col-span-6 space-y-6">
                <m.div
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.35, ease: EASE_EXECUTIVE }}
                  className="inline-flex items-center gap-2 rounded-full border border-border-epm bg-canvas px-3.5 py-1.5 text-xs font-semibold text-epm-deep"
                >
                  <Zap className="size-3.5 text-epm-brand" strokeWidth={2} aria-hidden="true" />
                  <span>Hackatón Innóvate Grupo EPM 2026</span>
                </m.div>

                <m.h1
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: 0.05, ease: EASE_EXECUTIVE }}
                  className="font-editorial text-3xl sm:text-4xl lg:text-[2.75rem] font-semibold text-ink leading-[1.12]"
                >
                  Del medidor horario AMI a decisiones concretas para EPM y cada hogar
                </m.h1>

                <m.p
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: 0.1, ease: EASE_EXECUTIVE }}
                  className="text-base sm:text-[17px] text-ink-muted leading-relaxed max-w-[56ch]"
                >
                  EnergiQ convierte lecturas horarias residenciales en un índice explicable,
                  simulación de flexibilidad ante El Niño y recomendaciones en kWh y COP que
                  protegen a los hogares más expuestos.
                </m.p>

                <m.div
                  initial={{ opacity: 0, y: 12 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.4, delay: 0.15, ease: EASE_EXECUTIVE }}
                  className="flex flex-wrap items-center gap-3 pt-1"
                >
                  <Link
                    to="/ingresar"
                    className="inline-flex items-center gap-2 ps-6 pe-5 py-3 rounded-full bg-epm-primary text-white text-sm sm:text-base font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
                  >
                    <span>Explorar plataforma</span>
                    <ArrowRight className="size-4" strokeWidth={2.1} aria-hidden="true" />
                  </Link>
                  <button
                    type="button"
                    onClick={() => setGuideOpen(true)}
                    className="inline-flex items-center gap-2 px-5 py-3 rounded-full border border-border-epm bg-surface text-ink text-sm sm:text-base font-semibold hover:bg-subtle transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
                  >
                    <BookOpen className="size-4 text-epm-deep" strokeWidth={1.9} aria-hidden="true" />
                    <span>Ver guía técnica</span>
                  </button>
                </m.div>

                <m.div
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.4, delay: 0.2, ease: EASE_EXECUTIVE }}
                  className="pt-2 flex flex-wrap items-center gap-x-6 gap-y-2 text-xs text-ink-muted"
                >
                  <span className="inline-flex items-center gap-1.5">
                    <CheckCircle2 className="size-3.5 text-epm-brand" aria-hidden="true" />
                    {summary
                      ? `${formatInt(summary.total_households)} hogares AMI analizados`
                      : "Pipeline AMI reproducible local"}
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <CheckCircle2 className="size-3.5 text-epm-brand" aria-hidden="true" />
                    ICE separado del Riesgo Tarifario
                  </span>
                  <span className="inline-flex items-center gap-1.5">
                    <CheckCircle2 className="size-3.5 text-epm-brand" aria-hidden="true" />
                    Exportación CSV / JSON / PDF
                  </span>
                </m.div>
              </div>

              <div className="lg:col-span-6">
                <div className="rounded-2xl border border-border-epm bg-canvas p-3 sm:p-4 shadow-[var(--shadow-card)]">
                  <div className="rounded-xl border border-border-epm bg-surface p-4 sm:p-5 space-y-4">
                    {showcaseDetail ? (
                      <>
                        <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-border-epm">
                          <div>
                            <p className="text-xs font-medium text-ink-muted">
                              Vista previa desde API · Hogar {showcaseDetail.household_id}
                            </p>
                            <h2 className="text-base font-bold text-ink mt-0.5">
                              Perfil horario AMI 24h y ventana punta
                            </h2>
                          </div>
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-peak-tint border border-[#EBD282] px-2.5 py-0.5 text-xs font-semibold text-[#6F4F00]">
                            Punta {peakStartLabel}–{peakEndLabel}
                          </span>
                        </div>

                        <div className="h-[205px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <AreaChart
                              data={showcaseDetail.hourly_curve}
                              margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
                            >
                              <ReferenceArea
                                x1={peakStartLabel}
                                x2={peakEndLabel}
                                fill="#F2C94C"
                                fillOpacity={0.22}
                                stroke="#E5B82E"
                                strokeOpacity={0.45}
                              />
                              <XAxis
                                dataKey="hour_label"
                                tick={{ fontSize: 11, fill: "#52635B" }}
                                interval={3}
                                axisLine={{ stroke: "#DCE4E0" }}
                                tickLine={false}
                              />
                              <YAxis
                                tick={{ fontSize: 11, fill: "#52635B" }}
                                axisLine={false}
                                tickLine={false}
                                unit=" kWh"
                              />
                              <Tooltip
                                contentStyle={CHART_TOOLTIP_STYLE}
                                formatter={(value) => [
                                  `${formatDec2(Number(value))} kWh`,
                                  "Demanda AMI",
                                ]}
                              />
                              <Area
                                type="monotone"
                                dataKey="household_kwh"
                                stroke="#008F4C"
                                strokeWidth={2.2}
                                fill="#008F4C"
                                fillOpacity={0.12}
                                isAnimationActive={shouldAnimateCharts()}
                                animationDuration={350}
                              />
                            </AreaChart>
                          </ResponsiveContainer>
                        </div>

                        <div className="grid sm:grid-cols-2 gap-3 pt-1">
                          <div className="epm-anchor-card rounded-xl p-3 text-white">
                            <div className="flex items-center justify-between">
                              <span className="text-xs font-medium text-white/80">
                                Puntaje ICE (AMI)
                              </span>
                              <Activity className="size-3.5 text-[#7EE8B0]" aria-hidden="true" />
                            </div>
                            <div className="mt-1 flex items-baseline gap-2">
                              <span className="text-xl font-bold text-white tabular-nums">
                                {formatDec1(showcaseDetail.ice_score)}
                                <span className="text-xs font-normal text-white/75">/100</span>
                              </span>
                              <span className="text-xs text-[#7EE8B0]">
                                · {showcaseDetail.segment_label}
                              </span>
                            </div>
                          </div>

                          <div className="rounded-lg border border-border-epm bg-surface p-3">
                            <div className="flex items-center justify-between gap-2">
                              <span className="text-xs font-medium text-ink-muted">
                                Riesgo Tarifario (separado)
                              </span>
                              <RiskBadge level={showcaseDetail.tariff_risk.level} compact />
                            </div>
                            {showcaseItem && (
                              <p className="mt-1.5 text-xs text-ink-muted tabular-nums">
                                Ahorro potencial:{" "}
                                <strong className="text-ink">
                                  {formatInt(showcaseItem.potential_saving_kwh)} kWh
                                </strong>{" "}
                                ({formatCop(showcaseItem.potential_saving_cop)}/mes)
                              </p>
                            )}
                          </div>
                        </div>
                      </>
                    ) : summary ? (
                      <>
                        <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-border-epm">
                          <div>
                            <p className="text-xs font-medium text-ink-muted">
                              Vista previa desde API · Cartera ({formatInt(summary.total_households)}{" "}
                              hogares)
                            </p>
                            <h2 className="text-base font-bold text-ink mt-0.5">
                              Distribución del Índice de Comportamiento Energético (ICE)
                            </h2>
                          </div>
                          <span className="inline-flex items-center gap-1.5 rounded-full bg-epm-tint border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold text-epm-deep tabular-nums">
                            ICE medio {formatDec1(summary.avg_ice)}/100
                          </span>
                        </div>

                        <div className="h-[205px] w-full">
                          <ResponsiveContainer width="100%" height="100%">
                            <BarChart
                              data={summary.ice_histogram}
                              margin={{ top: 8, right: 8, left: -20, bottom: 0 }}
                            >
                              <XAxis
                                dataKey="bin_label"
                                tick={{ fontSize: 10, fill: "#52635B" }}
                                axisLine={{ stroke: "#DCE4E0" }}
                                tickLine={false}
                              />
                              <YAxis
                                tick={{ fontSize: 11, fill: "#52635B" }}
                                axisLine={false}
                                tickLine={false}
                                allowDecimals={false}
                              />
                              <Tooltip
                                contentStyle={CHART_TOOLTIP_STYLE}
                                formatter={(value) => [`${value} hogares`, "Frecuencia"]}
                              />
                              <Bar dataKey="count" radius={[5, 5, 0, 0]} isAnimationActive={false}>
                                {summary.ice_histogram.map((entry) => (
                                  <Cell
                                    key={entry.bin_label}
                                    fill={getIceColor(entry.min_ice)}
                                  />
                                ))}
                              </Bar>
                            </BarChart>
                          </ResponsiveContainer>
                        </div>

                        {showcaseItem && (
                          <div className="grid sm:grid-cols-2 gap-3 pt-1">
                            <div className="rounded-lg border border-border-epm bg-canvas p-3">
                              <span className="text-xs font-medium text-ink-muted">
                                Hogar destacado ({showcaseItem.household_id})
                              </span>
                              <div className="mt-1 flex items-baseline gap-2">
                                <span className="text-xl font-bold text-ink tabular-nums">
                                  {formatDec1(showcaseItem.ice_score)}
                                  <span className="text-xs font-normal text-ink-muted">/100</span>
                                </span>
                                <span className="text-xs text-ink-muted">
                                  · {showcaseItem.segment_label}
                                </span>
                              </div>
                            </div>
                            <div className="rounded-lg border border-border-epm bg-surface p-3">
                              <div className="flex items-center justify-between gap-2">
                                <span className="text-xs font-medium text-ink-muted">
                                  Riesgo Tarifario (separado)
                                </span>
                                <RiskBadge level={showcaseItem.tariff_risk_level} compact />
                              </div>
                              <p className="mt-1.5 text-xs text-ink-muted tabular-nums">
                                Ahorro potencial:{" "}
                                <strong className="text-ink">
                                  {formatInt(showcaseItem.potential_saving_kwh)} kWh
                                </strong>{" "}
                                ({formatCop(showcaseItem.potential_saving_cop)}/mes)
                              </p>
                            </div>
                          </div>
                        )}
                      </>
                    ) : (
                      <div className="py-10 px-4 text-center space-y-3">
                        <p className="text-sm font-bold text-ink">
                          API local lista para recibir artefactos procesados
                        </p>
                        <p className="text-xs text-ink-muted max-w-sm mx-auto">
                          Ejecuta el pipeline analítico para generar <code>data/processed/</code> y
                          visualizar aquí la curva AMI 24h y la distribución ICE en vivo sin datos
                          simulados silenciosos.
                        </p>
                        <Link
                          to="/epm/auditoria"
                          className="inline-flex items-center gap-1.5 text-xs font-semibold text-epm-primary hover:text-epm-deep underline underline-offset-2"
                        >
                          <span>Ir a Auditoría Metodológica</span>
                          <ArrowRight className="size-3.5" aria-hidden="true" />
                        </Link>
                      </div>
                    )}
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        <section className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-12">
          <div className="max-w-2xl mb-8">
            <h2 className="text-2xl sm:text-[1.75rem] font-bold text-ink">
              Cuatro entregables diseñados para decisión operativa y cercanía con el usuario
            </h2>
            <p className="mt-2 text-sm sm:text-base text-ink-muted">
              Cada módulo traduce telemetría horaria en criterios trazables sin cajas negras ni
              estimaciones engañosas.
            </p>
          </div>

          <m.div
            initial={{ opacity: 0, y: 14 }}
            whileInView={{ opacity: 1, y: 0 }}
            viewport={{ once: true, amount: 0.2 }}
            transition={{ duration: 0.4, ease: EASE_EXECUTIVE }}
            className="grid sm:grid-cols-2 lg:grid-cols-4 border border-border-epm rounded-2xl bg-surface divide-y sm:divide-y-0 lg:divide-x divide-border-epm overflow-hidden"
          >
            {VALUE_PILLARS.map(({ icon: Icon, title, description }, index) => (
              <div
                key={title}
                className={`p-5 sm:p-6 flex flex-col gap-3 border-border-epm ${
                  index < 2 ? "sm:border-b lg:border-b-0" : ""
                } ${index % 2 === 0 ? "sm:border-e lg:border-e-0" : ""}`}
              >
                <div className="size-10 rounded-xl bg-epm-tint text-epm-deep flex items-center justify-center">
                  <Icon className="size-5" strokeWidth={1.85} aria-hidden="true" />
                </div>
                <h3 className="text-base font-bold text-ink">{title}</h3>
                <p className="text-sm text-ink-muted leading-relaxed">{description}</p>
              </div>
            ))}
          </m.div>
        </section>

        <section className="border-t border-border-epm bg-surface">
          <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 sm:py-12">
            <div className="flex flex-wrap items-end justify-between gap-4 mb-8">
              <div className="max-w-xl">
                <h2 className="text-2xl sm:text-[1.75rem] font-bold text-ink">
                  De la señal del medidor a la acción en tres pasos
                </h2>
                <p className="mt-2 text-sm sm:text-base text-ink-muted">
                  Una misma arquitectura analítica atiende tanto al gestor de cartera de EPM como al
                  cliente residencial.
                </p>
              </div>
              <Link
                to="/ingresar"
                className="inline-flex items-center gap-1.5 text-sm font-semibold text-epm-primary hover:text-epm-deep transition-colors"
              >
                <span>Probar ambos perfiles ahora</span>
                <ArrowRight className="size-4" strokeWidth={2} aria-hidden="true" />
              </Link>
            </div>

            <ol className="grid md:grid-cols-3 gap-6">
              {FLOW_STEPS.map((item) => (
                <li
                  key={item.step}
                  className="rounded-2xl border border-border-epm bg-canvas p-6 flex flex-col gap-3"
                >
                  <span className="inline-flex items-center justify-center w-9 h-7 rounded-md bg-epm-deep text-white text-xs font-bold tabular-nums">
                    {item.step}
                  </span>
                  <div>
                    <h3 className="text-base font-bold text-ink">{item.title}</h3>
                    <p className="text-xs font-semibold text-epm-mid mt-0.5">{item.subtitle}</p>
                  </div>
                  <p className="text-sm text-ink-muted leading-relaxed">{item.description}</p>
                </li>
              ))}
            </ol>
          </div>
        </section>
      </main>

      <footer className="border-t border-border-epm bg-canvas">
        <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-10 flex flex-col md:flex-row items-start md:items-center justify-between gap-6">
          <div className="space-y-2">
            <BrandLogo />
            <p className="text-xs text-ink-muted max-w-md">
              Plataforma analítica local desarrollada para el Hackatón Innóvate Grupo EPM 2026 bajo
              el concepto &ldquo;Del Medidor a la Acción&rdquo;.
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-x-6 gap-y-2 text-xs font-medium text-ink-muted">
            <a
              href={APP_LINKS.epmEnergia}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-epm-primary transition-colors"
            >
              <span>Energía EPM</span>
              <ExternalLink className="size-3" aria-hidden="true" />
            </a>
            <a
              href={APP_LINKS.epmSostenibilidad}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-epm-primary transition-colors"
            >
              <span>Sostenibilidad Grupo EPM</span>
              <ExternalLink className="size-3" aria-hidden="true" />
            </a>
            <a
              href={APP_LINKS.localTechnicalGuide}
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 hover:text-epm-primary transition-colors"
            >
              <span>Resumen técnico HTML</span>
              <ExternalLink className="size-3" aria-hidden="true" />
            </a>
            <Link to="/epm/auditoria" viewTransition className="hover:text-epm-primary transition-colors">
              Auditoría Metodológica
            </Link>
            <Link to="/ingresar" viewTransition className="hover:text-epm-primary transition-colors">
              Ingresar a la plataforma
            </Link>
            <button
              type="button"
              onClick={replayIntro}
              className="inline-flex items-center gap-1 text-ink-muted hover:text-epm-primary transition-colors"
            >
              <RotateCcw className="size-3" aria-hidden="true" />
              <span>Reproducir intro</span>
            </button>
          </div>
        </div>
      </footer>

      <TechnicalGuideModal open={guideOpen} onClose={() => setGuideOpen(false)} />
    </div>
  );
}
