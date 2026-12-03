import { useEffect, useMemo, useRef, useState } from "react";
import { AlertCircle, ArrowUpRight, Download, Droplets, Leaf, Scale, ShieldAlert, Sun } from "lucide-react";
import { m } from "motion/react";
import { Link } from "react-router";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "~/components/AppShell";
import { ConceptHintButton, SectionGlossaryTrigger } from "~/components/ConceptGlossary";
import { useAppState } from "~/context/AppStateContext";
import { useAnimatedNumber } from "~/hooks/useAnimatedNumber";
import {
  apiClient,
  type ElNinoSimulateRequest,
  type ElNinoSimulationResponse,
} from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE, getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatCop, formatCopCompact, formatDec1, formatDec2, formatInt } from "~/lib/format";
import { EASE_EXECUTIVE, shouldAnimateCharts, SPRING_SNAPPY } from "~/lib/motion";
import type { Route } from "./+types/epm.el-nino";

type PresetId = NonNullable<ElNinoSimulateRequest["preset"]>;

const PRESETS: Record<
  Exclude<PresetId, "personalizado">,
  { label: string; adoptionPct: number; peakShiftPct: number; tariffPct: number }
> = {
  conservador: { label: "Conservador", adoptionPct: 15, peakShiftPct: 12, tariffPct: 10 },
  base: { label: "Base", adoptionPct: 30, peakShiftPct: 22, tariffPct: 15 },
  ambicioso: { label: "Ambicioso", adoptionPct: 50, peakShiftPct: 32, tariffPct: 22 },
};

const PRESET_ORDER: Array<Exclude<PresetId, "personalizado">> = [
  "conservador",
  "base",
  "ambicioso",
];

export interface ElNinoTooltipPayloadItem {
  payload?: {
    label: string;
    baselineMw: number;
    flexibleMw: number;
  };
}

export interface ElNinoCurveTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<ElNinoTooltipPayloadItem>;
}

export function ElNinoCurveTooltip({ active, payload }: ElNinoCurveTooltipProps) {
  if (!active || !payload?.length || !payload[0]?.payload) return null;
  const { label, baselineMw, flexibleMw } = payload[0].payload;
  const deltaMw = flexibleMw - baselineMw;
  const isReduction = deltaMw < -0.0005;
  const isRebound = deltaMw > 0.0005;
  const deltaLabel = isReduction
    ? "Recorte en punta"
    : isRebound
      ? "Carga desplazada a valle"
      : "Sin cambio (fuera de intervención)";
  const deltaText = isRebound
    ? `+${formatDec2(deltaMw)} MW`
    : isReduction
      ? `-${formatDec2(Math.abs(deltaMw))} MW`
      : `${formatDec2(0)} MW`;
  const deltaBadgeClass = isReduction
    ? "border-epm-mid/40 bg-epm-tint text-epm-deep"
    : isRebound
      ? "border-[#EBD282] bg-peak-tint text-[#6F4F00]"
      : "border-border-epm bg-canvas text-ink-muted";
  const deltaTextClass = isReduction
    ? "text-epm-deep font-semibold"
    : isRebound
      ? "text-[#7A5600] font-semibold"
      : "text-ink-muted font-semibold";

  return (
    <div
      style={CHART_TOOLTIP_STYLE}
      className="space-y-1.5 rounded-[10px] border border-border-epm px-3.5 py-2.5 text-xs shadow-[var(--shadow-card)]"
    >
      <div className="flex items-center justify-between gap-2">
        <span className="font-bold text-ink tabular-nums">{label}</span>
        <span
          className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[10px] font-semibold ${deltaBadgeClass}`}
        >
          {deltaLabel}
        </span>
      </div>
      <div className="space-y-0.5 tabular-nums">
        <p className="text-ink-muted">
          <span className="font-medium">Demanda base (MW):</span> {formatDec1(baselineMw)} MW
        </p>
        <p className="text-ink">
          <span className="font-semibold text-epm-deep">Demanda con flexibilidad (MW):</span>{" "}
          {formatDec1(flexibleMw)} MW
        </p>
        <p className={deltaTextClass}>
          <span className="font-semibold">Δ MW:</span> {deltaText}
        </p>
      </div>
    </div>
  );
}

export async function clientLoader({
  request,
}: Route.ClientLoaderArgs): Promise<ElNinoSimulationResponse> {
  return apiClient.simulateElNino(
    {
      preset: "base",
      adoption_rate: 0.3,
      peak_shift_pct: 0.22,
      tariff_increase_pct: 0.15,
      horizon_months: 6,
    },
    request.signal,
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const message =
    error instanceof Error ? error.message : "No fue posible ejecutar la simulación inicial.";
  return (
    <AppShell
      title="Simulador El Niño y Riesgo Tarifario"
      subtitle="Evaluación de flexibilidad residencial en ventana punta y exposición tarifaria separada"
    >
      <section
        role="alert"
        className="rounded-2xl border border-risk-high-border bg-risk-high-bg p-6 space-y-2"
      >
        <h2 className="text-base font-bold text-risk-high">Simulador no disponible</h2>
        <p className="text-sm text-ink-muted">{message}</p>
      </section>
    </AppShell>
  );
}

export default function EpmElNinoRoute({ loaderData }: Route.ComponentProps) {
  const { dataStatus } = useAppState();
  const [activePreset, setActivePreset] = useState<PresetId>("base");
  const [adoptionPct, setAdoptionPct] = useState(30);
  const [peakShiftPct, setPeakShiftPct] = useState(22);
  const [tariffPct, setTariffPct] = useState(15);

  const [result, setResult] = useState<ElNinoSimulationResponse>(loaderData);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const isFirstRender = useRef(true);

  useEffect(() => {
    if (isFirstRender.current) {
      isFirstRender.current = false;
      return;
    }
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      apiClient
        .simulateElNino(
          {
            preset: activePreset,
            adoption_rate: adoptionPct / 100,
            peak_shift_pct: peakShiftPct / 100,
            tariff_increase_pct: tariffPct / 100,
            horizon_months: 6,
          },
          controller.signal,
        )
        .then((data) => {
          setResult(data);
          setError(null);
        })
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;
          setError(err instanceof Error ? err.message : "No fue posible ejecutar la simulación.");
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 120);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [activePreset, adoptionPct, peakShiftPct, tariffPct]);

  const selectPreset = (presetId: Exclude<PresetId, "personalizado">) => {
    const p = PRESETS[presetId];
    setActivePreset(presetId);
    setAdoptionPct(p.adoptionPct);
    setPeakShiftPct(p.peakShiftPct);
    setTariffPct(p.tariffPct);
  };

  const { peakStartLabel, peakEndLabel, peakWindowText } = getPeakWindowMeta(result.peak_hours);
  const cohortHouseholds = result.cohort_scale_households ?? 250_000;
  const sampleHouseholds =
    (result.sample_households && result.sample_households > 0
      ? result.sample_households
      : dataStatus?.sufficient_households) ?? null;

  const animatedCohortMw = useAnimatedNumber(result.cohort_avoided_peak_mw);
  const animatedCohortGwh = useAnimatedNumber(result.cohort_saved_gwh);
  const animatedCohortSavedCop = useAnimatedNumber(result.cohort_saved_cop ?? 0);
  const animatedCregHouseholds = useAnimatedNumber(result.cohort_creg_surcharge_households ?? 0);
  const animatedRiskCount = useAnimatedNumber(result.projected_high_risk_households);

  const chartData = useMemo(() => {
    if (!sampleHouseholds || sampleHouseholds <= 0) return [];
    const scale = cohortHouseholds / sampleHouseholds;
    return result.hourly_curve.map((pt) => ({
      label: pt.hour_label,
      baselineMw: Number(((pt.baseline_kw * scale) / 1000).toFixed(2)),
      flexibleMw: Number(((pt.flexible_kw * scale) / 1000).toFixed(2)),
    }));
  }, [result.hourly_curve, cohortHouseholds, sampleHouseholds]);

  return (
    <AppShell
      title="Simulador El Niño y Riesgo Tarifario"
      subtitle={`Evaluación de flexibilidad residencial en ventana punta (${peakWindowText}) y exposición tarifaria separada`}
      headerActions={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="inline-flex items-center gap-2 rounded-full bg-peak-tint border border-[#EBD282] px-3 py-1 text-xs font-semibold text-[#6F4F00]">
            <Sun className="size-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
            <span>Impacto potencial simulado (no ahorro observado)</span>
          </div>

          <a
            href={apiClient.getElNinoCsvUrl()}
            download
            className="inline-flex items-center gap-2 px-4 py-2 rounded-full bg-epm-primary text-white text-xs font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
          >
            <Download className="size-3.5" strokeWidth={2} aria-hidden="true" />
            <span>Descargar presets (CSV)</span>
          </a>
        </div>
      }
    >
      {/* Unified Preset Bar + 3 Full-Width KPIs (eliminates 400px left-column bento void) */}
      <section className="rounded-2xl border border-border-epm bg-surface p-3.5 sm:px-5 sm:py-3.5 flex flex-wrap items-center justify-between gap-3 shadow-[var(--shadow-card)]">
        <div
          className="flex flex-wrap items-center gap-2"
          role="group"
          aria-label="Escenarios predefinidos"
        >
          <span className="text-xs font-semibold text-ink-muted me-1">Escenario rápido:</span>
          {PRESET_ORDER.map((id) => {
            const preset = PRESETS[id];
            const selected = activePreset === id;
            return (
              <button
                key={id}
                type="button"
                onClick={() => selectPreset(id)}
                aria-pressed={selected}
                className={`relative overflow-hidden px-3.5 py-1.5 rounded-full text-xs font-semibold border transition-[color,border-color,transform] duration-150 active:scale-[0.96] ${
                  selected
                    ? "text-white border-epm-deep"
                    : "bg-canvas text-ink border-border-epm hover:border-epm-mid"
                }`}
              >
                {selected && (
                  <m.span
                    layoutId="el-nino-preset-pill"
                    transition={SPRING_SNAPPY}
                    aria-hidden="true"
                    className="absolute inset-0 bg-epm-deep rounded-full"
                  />
                )}
                <span className="relative z-10">{preset.label}</span>
              </button>
            );
          })}
          {activePreset === "personalizado" && (
            <span className="px-3 py-1 rounded-full text-xs font-semibold bg-peak-tint text-[#6F4F00] border border-[#EBD282]">
              Personalizado
            </span>
          )}
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <p className="text-xs text-ink-muted tabular-nums">
            Escala proyectada: muestra AMI{" "}
            <strong className="text-ink">
              n = {sampleHouseholds !== null ? formatInt(sampleHouseholds) : "—"}
            </strong>{" "}
            → cohorte residencial{" "}
            <strong className="text-ink">{formatInt(cohortHouseholds)} hogares EPM</strong>
          </p>
          <SectionGlossaryTrigger sectionId="epm_el_nino" />
        </div>
      </section>

      {error && (
        <div
          role="alert"
          className="rounded-2xl border border-risk-high-border bg-risk-high-bg p-4 text-sm text-risk-high"
        >
          {error}
        </div>
      )}

      <div className="grid sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="rounded-2xl border border-border-epm bg-surface p-4 sm:p-5 shadow-[var(--shadow-card)]">
          <div className="flex items-center gap-1.5">
            <p className="text-xs font-medium text-ink-muted">MW evitados en punta</p>
            <ConceptHintButton conceptId="ci_90_bootstrap" sectionId="epm_el_nino" />
          </div>
          <p className="mt-1.5 text-3xl font-bold text-epm-primary tabular-nums">
            {formatDec1(animatedCohortMw)}{" "}
            <span className="text-base font-semibold">MW</span>
          </p>
          <p className="mt-1 text-xs text-ink-muted tabular-nums">
            Muestra:{" "}
            <strong className="text-ink">{`${result.sample_avoided_peak_mw.toFixed(3)} MW`}</strong>{" "}
            ·{" "}
            <span className="text-[#7A5600] font-medium">
              {`≈ ${formatInt(result.equivalent_peak_homes ?? 0)} hogares`}
            </span>
          </p>
          {result.avoided_peak_mw_ci90 && (
            <p className="mt-1 text-[11px] font-medium text-epm-deep tabular-nums">
              {`IC 90%: ${formatDec1(result.avoided_peak_mw_ci90.lower)} – ${formatDec1(result.avoided_peak_mw_ci90.upper)} MW`}
            </p>
          )}
        </div>

        <div className="rounded-2xl border border-border-epm bg-surface p-4 sm:p-5 shadow-[var(--shadow-card)]">
          <p className="text-xs font-medium text-ink-muted">GWh y ahorro COP (6 meses)</p>
          <p className="mt-1.5 text-3xl font-bold text-ink tabular-nums">
            {formatDec2(animatedCohortGwh)}{" "}
            <span className="text-base font-semibold text-ink-muted">GWh</span>
          </p>
          <p className="mt-1 text-sm font-bold text-epm-primary tabular-nums">
            {`Ahorro cohorte: ${formatCopCompact(animatedCohortSavedCop)}`}
          </p>
          <p className="mt-0.5 text-xs text-ink-muted tabular-nums">
            Muestra:{" "}
            <strong className="text-ink">{`${result.sample_saved_gwh.toFixed(4)} GWh`}</strong>{" "}
            · {formatCop(result.sample_saved_cop ?? 0)}
          </p>
          {result.saved_gwh_ci90 && (
            <p className="mt-1 text-[11px] font-medium text-epm-deep tabular-nums">
              {`IC 90%: ${formatDec2(result.saved_gwh_ci90.lower)} – ${formatDec2(result.saved_gwh_ci90.upper)} GWh`}
            </p>
          )}
        </div>

        <div className="rounded-2xl border border-risk-medium-border bg-risk-medium-bg/65 p-4 sm:p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <div className="flex items-center gap-1.5">
                <p className="text-xs font-semibold text-risk-medium">
                  Riesgo recargo CREG 101 120 (&gt;110%)
                </p>
                <ConceptHintButton conceptId="creg_101_120" sectionId="epm_el_nino" align="end" />
              </div>
              <Scale className="size-4 text-risk-medium shrink-0" aria-hidden="true" />
            </div>
            <p className="mt-1.5 text-2xl sm:text-[1.7rem] font-bold text-ink tabular-nums">
              {formatInt(animatedCregHouseholds)}{" "}
              <span className="text-sm font-semibold text-ink-muted">hogares</span>
            </p>
            <p className="mt-1 text-xs text-ink-muted tabular-nums">
              Muestra:{" "}
              <strong className="text-ink">
                {formatInt(result.sample_creg_surcharge_households ?? 0)} de{" "}
                {formatInt(result.sample_households)} hogares
              </strong>
            </p>
            <p className="mt-0.5 text-xs font-semibold text-epm-deep tabular-nums">
              {`Recargos evitados: ${formatCopCompact(result.creg_surcharge_cop_avoided ?? 0)}`}
            </p>
          </div>
          <p className="mt-2 text-[11px] text-ink-muted leading-snug">
            Hogares en modalidad <strong>PREPAGO</strong> están exentos de recargo (CREG 101
            120/126/142).
          </p>
        </div>

        <div className="rounded-2xl border border-risk-high-border bg-risk-high-bg/75 p-4 sm:p-5 flex flex-col justify-between">
          <div>
            <div className="flex items-center justify-between gap-2">
              <p className="text-xs font-semibold text-risk-high">
                Clientes en riesgo tarifario
              </p>
              <ShieldAlert className="size-4 text-risk-high shrink-0" aria-hidden="true" />
            </div>
            <p className="mt-1.5 text-2xl sm:text-[1.7rem] font-bold text-ink tabular-nums">
              {formatInt(animatedRiskCount)}
            </p>
            <p className="mt-1 text-xs text-ink-muted tabular-nums">
              +{tariffPct}% tarifa ·{" "}
              <strong className="text-epm-deep">
                {`${formatInt(result.protected_households_from_mora ?? 0)} protegibles`}
              </strong>
            </p>
            {result.sample_high_risk_households !== null &&
              result.sample_high_risk_households !== undefined && (
                <p className="mt-1 text-[11px] text-ink-muted tabular-nums">
                  Muestra:{" "}
                  <strong className="text-ink">
                    {formatInt(result.sample_high_risk_households)} de{" "}
                    {formatInt(result.sample_households)} hogares
                  </strong>
                </p>
              )}
          </div>
          <Link
            to="/epm/clientes?risk_level=alto"
            className="mt-2 inline-flex items-center gap-1 text-xs font-semibold text-risk-high hover:underline"
          >
            <span>Priorizar en Cartera</span>
            <ArrowUpRight className="size-3.5" aria-hidden="true" />
          </Link>
        </div>
      </div>

      {/* Equivalencia Hidrológica (Nare–Guatapé) y Despacho Térmico Evitado (UPME 000085/2026) */}
      <section
        aria-label="Equivalencia hidrológica y emisiones térmicas evitadas"
        className="rounded-2xl border border-[#CBE5D6] bg-epm-tint/35 p-4 sm:p-5 shadow-[var(--shadow-card)] space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <h2 className="text-sm sm:text-base font-bold text-ink">
              Equivalencia sistémica: Recurso hídrico (Nare–Guatapé) y CO₂ evitado
            </h2>
            <ConceptHintButton conceptId="hydro_thermal_equiv" sectionId="epm_el_nino" />
          </div>
          <span className="inline-flex items-center rounded-full border border-[#CBE5D6] bg-surface px-2.5 py-0.5 text-[11px] font-semibold text-epm-deep">
            Fuentes públicas XM / EPM / UPME 2026
          </span>
        </div>

        <div className="grid md:grid-cols-2 gap-3.5">
          <div className="rounded-xl border border-border-epm bg-surface p-4 flex items-start gap-3">
            <div className="size-9 rounded-xl bg-epm-tint border border-[#CBE5D6] text-epm-deep flex items-center justify-center shrink-0">
              <Droplets className="size-4.5" aria-hidden="true" />
            </div>
            <div className="min-w-0 space-y-1">
              <p className="text-xs font-semibold text-ink-muted">
                Agua útil preservada (Cadena Nare–Guatapé)
              </p>
              <p className="text-xl sm:text-2xl font-bold text-epm-deep tabular-nums">
                {formatInt(result.hydro_water_preserved_m3 ?? 0)} m³{" "}
                <span className="text-xs font-semibold text-ink-muted">
                  (≈ {formatDec1(result.hydro_olympic_pools_equiv ?? 0)} piscinas olímpicas)
                </span>
              </p>
              <p className="text-[11px] text-ink-muted leading-snug">
                Factor de cadena 3,83 GWh/Mm³ (4.096 GWh útiles / 1.070,21 Mm³ en Peñol–Guatapé).
              </p>
            </div>
          </div>

          <div className="rounded-xl border border-border-epm bg-surface p-4 flex items-start gap-3">
            <div className="size-9 rounded-xl bg-epm-tint border border-[#CBE5D6] text-epm-primary flex items-center justify-center shrink-0">
              <Leaf className="size-4.5" aria-hidden="true" />
            </div>
            <div className="min-w-0 space-y-1">
              <p className="text-xs font-semibold text-ink-muted">
                Despacho térmico evitado (Res. UPME 000085 de 2026)
              </p>
              <p className="text-xl sm:text-2xl font-bold text-epm-primary tabular-nums">
                {formatDec1(result.co2_avoided_tons_marginal ?? 0)} tCO₂eq{" "}
                <span className="text-xs font-semibold text-ink-muted">
                  (piso SIN: {formatDec1(result.co2_avoided_tons_sin_avg ?? 0)} tCO₂eq)
                </span>
              </p>
              <p className="text-[11px] text-ink-muted leading-snug">
                Margen eficiencia UPME 0,607 tCO₂eq/MWh vs. promedio SIN El Niño 0,21742 tCO₂eq/MWh.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Balanced 4/8 Row: Sliders & Curve share equal height */}
      <div className="grid lg:grid-cols-12 gap-5 items-stretch">
        <section
          aria-label="Parámetros de simulación"
          className="lg:col-span-4 rounded-2xl border border-border-epm bg-surface p-5 space-y-5 flex flex-col justify-between shadow-[var(--shadow-card)]"
        >
          <div className="space-y-4">
            <div>
              <h2 className="text-base font-bold text-ink">Parámetros del escenario</h2>
              <p className="text-xs text-ink-muted mt-1">
                Ajusta las palancas de flexibilidad y choque tarifario en vivo.
              </p>
            </div>

            <div className="space-y-4">
              <div className="space-y-1.5">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="slider-adoption" className="text-sm font-semibold text-ink">
                    Tasa de adopción
                  </label>
                  <span className="text-sm font-bold text-epm-primary tabular-nums bg-epm-tint px-2.5 py-0.5 rounded-md">
                    {adoptionPct}%
                  </span>
                </div>
                <input
                  id="slider-adoption"
                  type="range"
                  min={5}
                  max={65}
                  step={1}
                  value={adoptionPct}
                  onChange={(e) => {
                    setActivePreset("personalizado");
                    setAdoptionPct(Number(e.target.value));
                  }}
                  className="epm-slider"
                />
                <div className="flex justify-between text-[11px] text-ink-muted tabular-nums">
                  <span>5%</span>
                  <span>{formatInt((cohortHouseholds * adoptionPct) / 100)} hogares activos</span>
                  <span>65%</span>
                </div>
              </div>

              <div className="space-y-1.5 pt-3 border-t border-border-epm">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="slider-shift" className="text-sm font-semibold text-ink">
                    Desplazamiento en punta
                  </label>
                  <span className="text-sm font-bold text-[#7A5600] tabular-nums bg-peak-tint px-2.5 py-0.5 rounded-md">
                    {peakShiftPct}%
                  </span>
                </div>
                <input
                  id="slider-shift"
                  type="range"
                  min={5}
                  max={40}
                  step={1}
                  value={peakShiftPct}
                  onChange={(e) => {
                    setActivePreset("personalizado");
                    setPeakShiftPct(Number(e.target.value));
                  }}
                  className="epm-slider epm-slider-gold"
                />
                <div className="flex justify-between text-[11px] text-ink-muted tabular-nums">
                  <span>5%</span>
                  <span>Ventana {peakWindowText}</span>
                  <span>40%</span>
                </div>
              </div>

              <div className="space-y-1.5 pt-3 border-t border-border-epm">
                <div className="flex items-center justify-between gap-2">
                  <label htmlFor="slider-tariff" className="text-sm font-semibold text-ink">
                    Incremento tarifario
                  </label>
                  <span className="text-sm font-bold text-risk-high tabular-nums bg-risk-high-bg px-2.5 py-0.5 rounded-md">
                    +{tariffPct}%
                  </span>
                </div>
                <input
                  id="slider-tariff"
                  type="range"
                  min={0}
                  max={35}
                  step={1}
                  value={tariffPct}
                  onChange={(e) => {
                    setActivePreset("personalizado");
                    setTariffPct(Number(e.target.value));
                  }}
                  className="epm-slider epm-slider-risk"
                />
                <div className="flex justify-between text-[11px] text-ink-muted tabular-nums">
                  <span>0%</span>
                  <span>Estrés económico separado</span>
                  <span>+35%</span>
                </div>
              </div>
            </div>
          </div>

          <div className="rounded-xl bg-canvas border border-border-epm p-3 text-xs text-ink-muted leading-relaxed flex items-start gap-2">
            <AlertCircle className="size-4 text-epm-deep shrink-0 mt-0.5" aria-hidden="true" />
            <p className="min-w-0">
              Todos los supuestos de escalamiento, IC 90 %, CREG 101 120 y tarifa efectiva están
              detallados en{" "}
              <a
                href="#supuestos-escenario"
                className="font-semibold text-epm-primary hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-epm-primary rounded-xs"
              >
                Supuestos del escenario ({formatInt(result.assumptions.length)})
              </a>
              .
            </p>
          </div>
        </section>

        <section className="lg:col-span-8 rounded-2xl border border-border-epm bg-surface p-5 shadow-[var(--shadow-card)] flex flex-col justify-between">
          <div className="flex flex-wrap items-start justify-between gap-3 mb-3">
            <div>
              <div className="flex items-center gap-2">
                <h2 className="text-base sm:text-lg font-bold text-ink">
                  Curva agregada horaria: demanda base vs. flexibilidad (MW)
                </h2>
                <ConceptHintButton conceptId="rebound_65_35" sectionId="epm_el_nino" />
              </div>
              <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
                Impacto potencial simulado en ventana punta {peakWindowText} sobre cohorte de{" "}
                {formatInt(cohortHouseholds)} hogares (35% ahorro neto y 65% carga desplazada a
                horario valle diurno 06:00–17:00).
              </p>
            </div>
            <span className="inline-flex items-center gap-1.5 rounded-full bg-peak-tint border border-[#EBD282] px-2.5 py-1 text-xs font-semibold text-[#6F4F00]">
              {loading ? "Actualizando..." : `Ventana punta ${peakWindowText}`}
            </span>
          </div>

          <div className="h-[280px] w-full">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={chartData} margin={{ top: 10, right: 12, left: -6, bottom: 4 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" vertical={false} />
                <ReferenceArea
                  x1={peakStartLabel}
                  x2={peakEndLabel}
                  fill="#F2C94C"
                  fillOpacity={0.24}
                  stroke="#E5B82E"
                  strokeOpacity={0.55}
                />
                <XAxis
                  dataKey="label"
                  tick={{ fontSize: 11, fill: "#52635B" }}
                  interval={2}
                  axisLine={{ stroke: "#DCE4E0" }}
                  tickLine={false}
                />
                <YAxis
                  tick={{ fontSize: 11, fill: "#52635B" }}
                  axisLine={false}
                  tickLine={false}
                  unit=" MW"
                />
                <Tooltip content={<ElNinoCurveTooltip />} />
                <Legend
                  verticalAlign="top"
                  align="right"
                  wrapperStyle={{ fontSize: "12px", paddingBottom: "8px" }}
                  formatter={(value) =>
                    value === "baselineMw" ? "Demanda base (MW)" : "Demanda con flexibilidad (MW)"
                  }
                />
                <Line
                  type="monotone"
                  dataKey="baselineMw"
                  stroke="#697B72"
                  strokeWidth={2}
                  strokeDasharray="5 4"
                  dot={false}
                  isAnimationActive={shouldAnimateCharts()}
                  animationDuration={350}
                />
                <Area
                  type="monotone"
                  dataKey="flexibleMw"
                  stroke="#008F4C"
                  strokeWidth={2.5}
                  fill="#008F4C"
                  fillOpacity={0.13}
                  dot={false}
                  isAnimationActive={shouldAnimateCharts()}
                  animationDuration={350}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </div>
        </section>
      </div>

      {/* Complete scenario assumptions without truncation */}
      <section
        id="supuestos-escenario"
        aria-labelledby="el-nino-assumptions-heading"
        className="rounded-2xl border border-border-epm bg-surface p-5 shadow-[var(--shadow-card)] space-y-3"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 min-w-0">
            <AlertCircle className="size-4 text-epm-deep shrink-0" aria-hidden="true" />
            <h2 id="el-nino-assumptions-heading" className="text-base font-bold text-ink">
              Supuestos metodológicos y trazabilidad del escenario ({formatInt(result.assumptions.length)})
            </h2>
          </div>
          <span className="inline-flex items-center rounded-full border border-border-epm bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
            Sin truncado · 100 % visibles
          </span>
        </div>
        <ul className="grid md:grid-cols-2 gap-2.5 text-xs text-ink-muted leading-relaxed">
          {result.assumptions.map((line) => (
            <li
              key={line}
              className="rounded-xl border border-border-epm bg-canvas/70 px-3.5 py-2.5 min-w-0"
            >
              {line}
            </li>
          ))}
        </ul>
      </section>

      {/* Adaptive segment contribution strip */}
      {(result.segment_contributions ?? []).length > 0 && (
        <section className="rounded-2xl border border-border-epm bg-surface p-5 shadow-[var(--shadow-card)] space-y-3.5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <h2 className="text-base font-bold text-ink">
                ¿Dónde está el MW evitable en punta?
              </h2>
              <p className="text-xs text-ink-muted mt-0.5">
                Reparto proporcional al volumen de hogares y su demanda en ventana punta{" "}
                {peakWindowText} para enfocar portafolio y aliviar red.
              </p>
            </div>
          </div>

          <div
            className={`grid sm:grid-cols-2 ${
              (result.segment_contributions ?? []).length === 1
                ? "xl:grid-cols-1"
                : (result.segment_contributions ?? []).length === 2
                  ? "xl:grid-cols-2"
                  : (result.segment_contributions ?? []).length === 3
                    ? "xl:grid-cols-3"
                    : "xl:grid-cols-4"
            } gap-3.5`}
          >
            {(result.segment_contributions ?? []).map((seg) => (
              <div
                key={seg.segment}
                className="rounded-xl border border-border-epm bg-canvas p-3.5 space-y-1.5"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-bold text-ink truncate">{seg.label}</span>
                  <span className="font-bold text-epm-primary tabular-nums shrink-0">
                    {formatDec1(seg.avoided_peak_mw)} MW ({formatDec1(seg.share_pct)}%)
                  </span>
                </div>
                <div className="h-2 w-full rounded-full bg-subtle overflow-hidden">
                  <m.div
                    className="h-full rounded-full bg-epm-primary"
                    initial={{ width: 0 }}
                    animate={{ width: `${Math.min(100, Math.max(4, seg.share_pct))}%` }}
                    transition={{ duration: 0.4, ease: EASE_EXECUTIVE }}
                  />
                </div>
                <p className="text-[11px] text-ink-muted tabular-nums">
                  {formatInt(seg.households_count)} hogares ·{" "}
                  {seg.avg_peak_kw != null
                    ? `${formatDec2(seg.avg_peak_kw)} kW/hogar en punta`
                    : "sin potencia punta"}
                </p>
              </div>
            ))}
          </div>
        </section>
      )}
    </AppShell>
  );
}
