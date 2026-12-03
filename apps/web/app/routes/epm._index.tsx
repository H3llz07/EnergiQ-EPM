import { ArrowUpRight, Download, ShieldAlert } from "lucide-react";
import { Link, useNavigate } from "react-router";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ReferenceLine,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "~/components/AppShell";
import { ConceptHintButton, SectionGlossaryTrigger } from "~/components/ConceptGlossary";
import { RiskBadge } from "~/components/RiskBadge";
import { getSegmentVisual } from "~/config/segments";
import { useAppState } from "~/context/AppStateContext";
import { apiClient, type PortfolioSummaryResponse } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE, getIceColor } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatInt, formatPct } from "~/lib/format";
import { shouldAnimateCharts, useAnimatedNumber } from "~/lib/motion";
import type { Route } from "./+types/epm._index";

export async function clientLoader({
  request,
}: Route.ClientLoaderArgs): Promise<PortfolioSummaryResponse> {
  return apiClient.getPortfolioSummary(request.signal);
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const message =
    error instanceof Error ? error.message : "No se encontraron artefactos procesados en data/processed/.";
  return (
    <AppShell
      title="Resumen Ejecutivo de Cartera"
      subtitle="Panorama consolidado del comportamiento energético residencial AMI"
    >
      <section
        role="alert"
        className="rounded-2xl border border-risk-high-border bg-risk-high-bg p-6 space-y-2"
      >
        <h2 className="text-base font-bold text-risk-high">Resumen de cartera no disponible</h2>
        <p className="text-sm text-ink-muted">{message}</p>
      </section>
    </AppShell>
  );
}

export default function EpmOverviewRoute({ loaderData }: Route.ComponentProps) {
  const navigate = useNavigate();
  const { dataStatus } = useAppState();
  const summary = loaderData;

  const predominantSegment = summary.segments[0] ?? null;
  const highRiskPct =
    summary.total_households > 0
      ? (summary.high_risk_households / summary.total_households) * 100
      : 0;
  const animTotalHouseholds = useAnimatedNumber(summary.total_households, { decimals: 0 });
  const animAvgIce = useAnimatedNumber(summary.avg_ice, { decimals: 1 });
  const animSavingCop = useAnimatedNumber(summary.total_potential_saving_cop_month, { decimals: 0 });
  const animHighRisk = useAnimatedNumber(summary.high_risk_households, { decimals: 0 });

  const meanBinLabel =
    summary.ice_histogram.find(
      (b) => summary.avg_ice >= b.min_ice && summary.avg_ice <= b.max_ice,
    )?.bin_label ?? summary.ice_histogram[0]?.bin_label;

  return (
    <AppShell
      title="Resumen Ejecutivo de Cartera"
      subtitle={`Panorama consolidado del comportamiento energético residencial AMI (n = ${formatInt(summary.total_households)} hogares)`}
      headerActions={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="text-xs text-ink-muted tabular-nums">
            {dataStatus ? (
              <>
                Cobertura temporal:{" "}
                <strong className="font-semibold text-ink">
                  {formatInt(dataStatus.temporal_coverage_days)} días
                </strong>{" "}
                · {formatInt(dataStatus.sufficient_households)} hogares suficientes
              </>
            ) : (
              "Datos servidos directamente desde artefactos locales de EnergiQ"
            )}
          </p>
          <div className="flex flex-wrap items-center gap-2.5">
            <SectionGlossaryTrigger sectionId="epm_overview" />
            <Link
              to="/epm/el-nino"
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full border border-border-epm bg-surface text-xs font-semibold text-ink hover:bg-subtle transition-colors"
            >
              <span>Abrir Simulador El Niño</span>
              <ArrowUpRight className="size-3.5" aria-hidden="true" />
            </Link>
            <a
              href={apiClient.getPortfolioCsvUrl()}
              download="portafolio.csv"
              className="inline-flex items-center gap-2 px-4 py-2 rounded-full border border-epm-primary/30 bg-epm-tint text-epm-deep text-xs font-semibold hover:bg-epm-primary/15 transition-colors"
            >
              <Download className="size-3.5" strokeWidth={2} aria-hidden="true" />
              <span>Descargar portafolio (CSV)</span>
            </a>
            <a
              href={apiClient.getIceTableCsvUrl()}
              download="tabla_ice_hogares.csv"
              className="inline-flex items-center gap-2 ps-4 pe-4 py-2 rounded-full bg-epm-primary text-white text-xs font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
            >
              <Download className="size-3.5" strokeWidth={2} aria-hidden="true" />
              <span>Descargar tabla ICE (CSV)</span>
            </a>
          </div>
        </div>
      }
    >
      <section
        aria-label="Indicadores clave de cartera"
        className="rounded-2xl border border-border-epm bg-surface shadow-[var(--shadow-card)] overflow-hidden"
      >
        <dl className="grid sm:grid-cols-2 xl:grid-cols-4 divide-y sm:divide-y-0 xl:divide-x divide-border-epm">
          <div className="p-5 sm:border-b sm:border-e xl:border-b-0 xl:border-e-0 border-border-epm">
            <dt className="text-xs font-medium text-ink-muted">Hogares analizados</dt>
            <dd className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-bold text-ink tabular-nums">
                {formatInt(animTotalHouseholds)}
              </span>
              <span className="text-xs font-medium text-epm-mid">medidores AMI</span>
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted tabular-nums">
              Consumo medio: {formatInt(summary.avg_monthly_kwh)} kWh/mes
            </p>
          </div>

          <div className="p-5 sm:border-b xl:border-b-0 border-border-epm">
            <dt className="text-xs font-medium text-ink-muted">ICE promedio de cartera</dt>
            <dd className="mt-2 flex items-baseline gap-2">
              <span className="text-3xl font-bold text-ink tabular-nums">
                {formatDec1(animAvgIce)}
              </span>
              <span className="text-sm text-ink-muted tabular-nums">/ 100</span>
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted">
              Exclusivo desempeño eléctrico relativo a pares
            </p>
          </div>

          <div className="p-5 sm:border-e xl:border-e-0 border-border-epm">
            <dt className="text-xs font-medium text-ink-muted">Segmento predominante</dt>
            <dd className="mt-2 text-lg font-bold text-ink leading-snug">
              {predominantSegment?.label ?? "Sin segmentos"}
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted tabular-nums">
              {predominantSegment ? (
                <>
                  Representa el{" "}
                  <strong className="font-semibold text-ink">
                    {formatDec1(predominantSegment.share_pct)}%
                  </strong>{" "}
                  de la cartera analizada
                </>
              ) : (
                "Sin hogares segmentados"
              )}
            </p>
          </div>

          <div className="p-5">
            <dt className="text-xs font-medium text-ink-muted">Potencial mensual estimado</dt>
            <dd className="mt-2 text-2xl sm:text-[1.65rem] font-bold text-epm-primary tabular-nums">
              {formatCop(animSavingCop)}
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted">
              Potencial simulado agregado sobre la cohorte activa
            </p>
          </div>
        </dl>
      </section>

      <div className="grid lg:grid-cols-12 gap-5 items-stretch">
        <section className="lg:col-span-8 rounded-2xl border border-border-epm bg-surface p-5 shadow-[var(--shadow-card)] flex flex-col justify-between gap-3">
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold text-ink">
                  Distribución del Índice de Comportamiento Energético (ICE 0–100)
                </h2>
                <ConceptHintButton conceptId="ice" sectionId="epm_overview" />
              </div>
              <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
                Haz clic en cualquier barra o rango inferior para filtrar esos hogares en Cartera
                Prioritaria.
              </p>
            </div>
            <div className="flex items-center gap-3 text-xs text-ink-muted">
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-xs bg-[#1F5E43]" aria-hidden="true" />
                ICE &ge; 75
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-xs bg-[#008F4C]" aria-hidden="true" />
                50–74
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="size-2.5 rounded-xs bg-[#E5B82E]" aria-hidden="true" />
                &lt; 50
              </span>
            </div>
          </div>

          <div className="h-[260px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart
                data={summary.ice_histogram}
                margin={{ top: 14, right: 14, left: -10, bottom: 8 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" vertical={false} />
                <XAxis
                  dataKey="bin_label"
                  interval={0}
                  tick={{ fontSize: 11, fill: "#52635B" }}
                  axisLine={{ stroke: "#DCE4E0" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 12, fill: "#52635B" }}
                  axisLine={false}
                  tickLine={false}
                  allowDecimals={false}
                />
                <Tooltip
                  cursor={{ fill: "#EFF4F1" }}
                  contentStyle={CHART_TOOLTIP_STYLE}
                  formatter={(value) => {
                    const n = Number(value);
                    return [n === 1 ? "1 hogar" : `${n} hogares`, "Frecuencia"];
                  }}
                  labelFormatter={(label) => `Rango ICE ${label}`}
                />
                {meanBinLabel && (
                  <ReferenceLine
                    x={meanBinLabel}
                    stroke="#1F5E43"
                    strokeDasharray="4 4"
                    label={{
                      value: `Promedio ${formatDec1(summary.avg_ice)}`,
                      position: "top",
                      fill: "#1F5E43",
                      fontSize: 11,
                      fontWeight: 600,
                    }}
                  />
                )}
                <Bar
                  dataKey="count"
                  radius={[6, 6, 0, 0]}
                  isAnimationActive={shouldAnimateCharts()}
                  animationDuration={350}
                  className="cursor-pointer"
                  onClick={(_entry, index) => {
                    const bin = summary.ice_histogram[index];
                    if (bin) {
                      navigate(`/epm/clientes?min_ice=${bin.min_ice}&max_ice=${bin.max_ice}`);
                    }
                  }}
                >
                  {summary.ice_histogram.map((entry) => (
                    <Cell key={entry.bin_label} fill={getIceColor(entry.min_ice)} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          </div>

          {/* Keyboard-accessible drill-down links matching clickable bars */}
          <div className="flex flex-wrap items-center gap-1.5 pt-2 border-t border-border-epm">
            <span className="text-[11px] font-medium text-ink-muted me-1">
              Filtrar rango rápido:
            </span>
            {summary.ice_histogram
              .filter((b) => b.count > 0)
              .map((bin) => (
                <Link
                  key={bin.bin_label}
                  to={`/epm/clientes?min_ice=${bin.min_ice}&max_ice=${bin.max_ice}`}
                  className="rounded-full border border-border-epm bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-muted hover:text-epm-primary hover:border-epm-primary transition-colors tabular-nums"
                >
                  {bin.bin_label} ({bin.count})
                </Link>
              ))}
          </div>
        </section>

        <aside className="lg:col-span-4 rounded-2xl border border-risk-high-border bg-risk-high-bg/70 p-5 flex flex-col justify-between gap-4">
          <div className="flex items-start justify-between gap-3">
            <div className="space-y-1">
              <div className="flex items-center gap-1.5">
                <h2 className="text-base font-bold text-ink">
                  Riesgo Tarifario (indicador separado)
                </h2>
                <ConceptHintButton conceptId="tariff_risk" sectionId="epm_overview" align="end" />
              </div>
              <p className="text-xs text-ink-muted leading-relaxed">
                No se mezcla ni penaliza el puntaje ICE. Identifica hogares que requieren
                acompañamiento preventivo ante variaciones tarifarias.
              </p>
            </div>
            <div className="size-9 rounded-xl bg-surface border border-risk-high-border text-risk-high flex items-center justify-center shrink-0">
              <ShieldAlert className="size-4.5" strokeWidth={2} aria-hidden="true" />
            </div>
          </div>

          <div className="rounded-xl bg-surface border border-risk-high-border p-4">
            <p className="text-xs font-medium text-ink-muted">Hogares en riesgo tarifario alto</p>
            <div className="mt-1.5 flex items-baseline gap-2">
              <span className="text-3xl font-bold text-risk-high tabular-nums">
                {formatInt(animHighRisk)}
              </span>
              <span className="text-xs font-semibold text-ink-muted tabular-nums">
                de {formatInt(summary.total_households)} ({formatDec1(highRiskPct)}%)
              </span>
            </div>

            <ul className="mt-3 pt-3 border-t border-border-epm space-y-2 text-xs tabular-nums">
              {summary.tariff_risk_distribution.map((item) => (
                <li key={item.risk_level} className="flex items-center justify-between gap-2">
                  <RiskBadge level={item.risk_level} compact />
                  <span className="font-semibold text-ink">
                    {formatInt(item.count)} ({formatDec1(item.share_pct)}%)
                  </span>
                </li>
              ))}
            </ul>

            <div className="mt-3 pt-3 border-t border-border-epm flex items-center justify-between gap-2 text-xs tabular-nums">
              <span className="inline-flex items-center gap-1.5 font-medium text-ink-muted">
                <span>CREG 101 120 (recargo)</span>
                <ConceptHintButton conceptId="creg_101_120" sectionId="epm_overview" align="end" />
              </span>
              <span className="inline-flex items-center rounded-full border border-risk-medium-border bg-risk-medium-bg px-2.5 py-0.5 font-semibold text-risk-medium">
                {formatInt(summary.creg_surcharge_risk_households ?? 0)}{" "}
                {(summary.creg_surcharge_risk_households ?? 0) === 1
                  ? "hogar en banda >110%"
                  : "hogares en banda >110%"}
              </span>
            </div>
          </div>

          <Link
            to="/epm/clientes?risk_level=alto"
            className="w-full inline-flex items-center justify-center gap-1.5 px-4 py-2.5 rounded-full border border-risk-high-border bg-surface text-xs font-semibold text-risk-high hover:bg-risk-high hover:text-white transition-colors duration-150"
          >
            <span>Ver hogares en riesgo alto</span>
            <ArrowUpRight className="size-3.5" aria-hidden="true" />
          </Link>
        </aside>
      </div>

      <section className="rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 shadow-[var(--shadow-card)]">
        <div className="flex flex-wrap items-end justify-between gap-3 mb-5">
          <div className="space-y-1">
            <h2 className="text-base sm:text-lg font-bold text-ink">
              Comparativa de segmentos energéticos
            </h2>
            <p className="text-xs sm:text-sm text-ink-muted">
              Perfiles de comportamiento identificados sobre la curva horaria AMI normalizada.
            </p>
            {summary.segments.length > 0 && summary.segments.length < 4 && (
              <p className="inline-flex items-center gap-1.5 rounded-full border border-border-epm bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-muted tabular-nums">
                {summary.segments.length} perfiles robustos seleccionados automáticamente (soporte
                mínimo ≥ 3 hogares por clúster sobre n = {formatInt(summary.total_households)})
              </p>
            )}
          </div>
          <Link
            to="/epm/clientes"
            className="inline-flex items-center gap-1 text-xs font-semibold text-epm-primary hover:text-epm-deep"
          >
            <span>Explorar todos los hogares</span>
            <ArrowUpRight className="size-3.5" aria-hidden="true" />
          </Link>
        </div>

        <div
          data-testid="epm-segments-grid"
          className={`grid md:grid-cols-2 ${
            summary.segments.length === 1
              ? "xl:grid-cols-1"
              : summary.segments.length === 2
                ? "xl:grid-cols-2"
                : summary.segments.length === 3
                  ? "xl:grid-cols-3"
                  : "xl:grid-cols-4"
          } gap-4`}
        >
          {summary.segments.map((seg) => {
            const visual = getSegmentVisual(seg.segment, seg.label);
            return (
              <Link
                key={seg.segment}
                to={`/epm/clientes?segment=${encodeURIComponent(seg.segment)}`}
                className="group rounded-xl border border-border-epm bg-canvas/70 hover:bg-surface hover:border-epm-mid p-4 flex flex-col justify-between gap-4 transition-colors duration-150"
              >
                <div className="space-y-2.5">
                  <div className="flex items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-2 text-sm font-bold text-ink">
                      <span
                        className="size-2.5 rounded-full shrink-0"
                        style={{ backgroundColor: visual.color }}
                        aria-hidden="true"
                      />
                      {seg.label}
                    </span>
                    <ArrowUpRight
                      className="size-4 text-ink-muted group-hover:text-epm-primary transition-colors shrink-0"
                      aria-hidden="true"
                    />
                  </div>

                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-xs tabular-nums">
                      <span className="text-ink-muted">
                        {seg.households_count === 1
                          ? "1 hogar"
                          : `${formatInt(seg.households_count)} hogares`}
                      </span>
                      <span className="font-semibold text-ink">
                        {formatPct(seg.share_pct, 1)}
                      </span>
                    </div>
                    <div className="h-2 w-full rounded-full bg-border-epm/80 overflow-hidden">
                      <div
                        className="h-full rounded-full"
                        style={{ width: `${seg.share_pct}%`, backgroundColor: visual.color }}
                      />
                    </div>
                  </div>
                </div>

                <dl className="grid grid-cols-2 gap-x-3 gap-y-2 pt-3 border-t border-border-epm text-xs tabular-nums">
                  <div>
                    <dt className="text-ink-muted">ICE medio</dt>
                    <dd className="font-bold text-ink">{formatDec1(seg.avg_ice)} / 100</dd>
                  </div>
                  <div>
                    <dt className="text-ink-muted">Consumo medio</dt>
                    <dd className="font-semibold text-ink">
                      {formatInt(seg.avg_monthly_kwh)} kWh
                    </dd>
                  </div>
                  <div className="col-span-2 pt-1.5 border-t border-border-epm/60 flex items-center justify-between gap-2">
                    <dt className="text-ink-muted">Oportunidad mensual</dt>
                    <dd className="font-bold text-epm-primary">
                      {formatCop(seg.potential_saving_cop_month ?? 0)}
                      <span className="ms-1 text-[11px] font-medium text-ink-muted">
                        ({formatInt(seg.potential_saving_kwh_month ?? 0)} kWh)
                      </span>
                    </dd>
                  </div>
                </dl>
              </Link>
            );
          })}
        </div>
      </section>

      {(summary.pillar_impact_matrix ?? []).length > 0 && (
        <section className="rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 shadow-[var(--shadow-card)] space-y-4">
          <div>
            <h2 className="text-base sm:text-lg font-bold text-ink">
              Matriz de Impacto por Pilar (Hallazgo → Decisión → Energía y COP)
            </h2>
            <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
              Trazabilidad ejecutiva de los 5 pilares analíticos sobre la cartera evaluada.
            </p>
          </div>
          <ol className="space-y-3">
            {(summary.pillar_impact_matrix ?? []).map((row) => (
              <li
                key={row.pillar}
                className="rounded-xl border border-border-epm bg-canvas/55 p-4 sm:p-5 space-y-3.5"
              >
                <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-2.5 pb-3 border-b border-border-epm/80">
                  <h3 className="text-sm sm:text-base font-bold text-ink">{row.pillar}</h3>
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="inline-flex items-center rounded-lg border border-[#CBE5D6] bg-epm-tint/65 px-2.5 py-1 text-xs font-semibold text-epm-deep tabular-nums">
                      Energía: {row.energy_impact}
                    </span>
                    <span className="inline-flex items-center rounded-lg border border-epm-primary/25 bg-epm-primary/10 px-2.5 py-1 text-xs font-bold text-epm-primary tabular-nums">
                      Dinero: {row.money_impact_cop}
                    </span>
                  </div>
                </div>

                <div className="grid md:grid-cols-2 gap-3.5 text-xs sm:text-sm">
                  <div className="rounded-lg bg-surface border border-border-epm/80 p-3 space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-ink-muted">
                      Hallazgo
                    </p>
                    <p className="text-ink-muted leading-relaxed">{row.finding}</p>
                  </div>
                  <div className="rounded-lg bg-surface border border-border-epm/80 p-3 space-y-1">
                    <p className="text-[11px] font-semibold uppercase tracking-wide text-epm-deep">
                      Decisión
                    </p>
                    <p className="text-ink leading-relaxed">{row.decision}</p>
                  </div>
                </div>
              </li>
            ))}
          </ol>
        </section>
      )}
    </AppShell>
  );
}
