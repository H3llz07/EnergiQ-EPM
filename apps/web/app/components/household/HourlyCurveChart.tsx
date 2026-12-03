import { useMemo } from "react";
import { ConceptHintButton } from "~/components/ConceptGlossary";
import { AlertCircle } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ReferenceLine,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HouseholdDetailResponse } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE, getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatDec1, formatDec2, formatInt } from "~/lib/format";
import { shouldAnimateCharts } from "~/lib/motion";

const PEAK_REGIME_LABELS: Record<string, string> = {
  madrugada: "Madrugada",
  manana: "Mañana",
  tarde: "Tarde",
  punta_sin: "En punta SIN",
  noche_tardia: "Noche tardía",
  diurno: "Diurno",
  nocturno: "Nocturno",
};

interface HourlyCurveChartProps {
  household: HouseholdDetailResponse;
}

export interface HourlyCurveTooltipPayloadItem {
  payload?: {
    label: string;
    kw: number;
    segmentAvgKw: number;
    anomalyKw: number | null;
  };
}

export interface HourlyCurveTooltipProps {
  active?: boolean;
  payload?: ReadonlyArray<HourlyCurveTooltipPayloadItem>;
  householdId: string;
  segmentLabel: string;
  personalPeakLabel?: string | null;
}

export function formatAnomalyTimestamp(ts: string): string {
  const clean = ts.trim();
  const match = /^(\d{4}-\d{2}-\d{2})[T ](\d{2}:\d{2})/.exec(clean);
  if (match) {
    return `${match[1]} · ${match[2]}`;
  }
  return clean;
}

export function HourlyCurveTooltip({
  active,
  payload,
  householdId,
  segmentLabel,
  personalPeakLabel,
}: HourlyCurveTooltipProps) {
  if (!active || !payload?.length || !payload[0]?.payload) return null;
  const pt = payload[0].payload;
  const hasAnomaly = pt.anomalyKw !== null && pt.anomalyKw !== undefined;
  const isPersonalPeak = Boolean(personalPeakLabel && pt.label === personalPeakLabel);

  return (
    <div
      style={CHART_TOOLTIP_STYLE}
      className="space-y-1.5 rounded-[10px] border border-border-epm px-3.5 py-2.5 text-xs shadow-[var(--shadow-card)]"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-bold text-ink tabular-nums">{pt.label}</span>
        {isPersonalPeak && (
          <span className="inline-flex items-center rounded-full bg-epm-tint border border-[#CBE5D6] px-2 py-0.5 text-[10px] font-semibold text-epm-deep">
            Hora pico personal 24h
          </span>
        )}
        {hasAnomaly && (
          <span className="inline-flex items-center rounded-full bg-risk-high-bg border border-risk-high-border px-2 py-0.5 text-[10px] font-semibold text-risk-high">
            Franja con anomalías recurrentes
          </span>
        )}
      </div>
      <div className="space-y-0.5 tabular-nums">
        <p className="text-ink">
          <span className="font-semibold text-epm-deep">Hogar {householdId}:</span>{" "}
          {formatDec2(pt.kw)} kW
        </p>
        <p className="text-ink-muted">
          <span className="font-medium">Promedio {segmentLabel}:</span>{" "}
          {formatDec2(pt.segmentAvgKw)} kW
        </p>
      </div>
    </div>
  );
}

export function HourlyCurveChart({ household }: HourlyCurveChartProps) {
  const { peakStartLabel, peakEndLabel, peakWindowText } = getPeakWindowMeta(household.peak_hours);
  const anomalyTotal = household.anomaly_total_count ?? household.anomalies.length;
  const hasPersonalPeak =
    household.personal_peak_hour !== null && household.personal_peak_hour !== undefined;
  const personalPeakLabel = hasPersonalPeak
    ? `${String(household.personal_peak_hour).padStart(2, "0")}:00`
    : null;
  const personalPeakInSinWindow =
    hasPersonalPeak && household.peak_hours.includes(household.personal_peak_hour as number);
  const regimeText = household.peak_regime
    ? (PEAK_REGIME_LABELS[household.peak_regime] ?? household.peak_regime)
    : null;

  const chartData = useMemo(
    () =>
      household.hourly_curve.map((pt) => ({
        label: pt.hour_label,
        kw: pt.household_kwh,
        segmentAvgKw: pt.segment_avg_kwh,
        anomalyKw: pt.is_anomaly ? pt.household_kwh : null,
      })),
    [household.hourly_curve],
  );

  const hasRecurrentAnomalies = useMemo(
    () => chartData.some((d) => d.anomalyKw !== null),
    [chartData],
  );

  const renderChartLayers = (animate: boolean) => (
    <>
      <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" vertical={false} />
      <ReferenceArea
        x1={peakStartLabel}
        x2={peakEndLabel}
        fill="#F2C94C"
        fillOpacity={0.22}
        stroke="#E5B82E"
        strokeOpacity={0.5}
      />
      {personalPeakLabel && (
        <ReferenceLine
          x={personalPeakLabel}
          stroke="#0F4C5C"
          strokeWidth={2}
          strokeDasharray="4 3"
          label={{
            value: `Pico personal ${personalPeakLabel}`,
            position: "top",
            offset: 10,
            dx:
              (household.personal_peak_hour ?? 12) >= 20
                ? -36
                : (household.personal_peak_hour ?? 12) <= 2
                  ? 36
                  : 0,
            fill: "#0F4C5C",
            fontSize: 11,
            fontWeight: 700,
          }}
        />
      )}
      <XAxis
        dataKey="label"
        tick={{ fontSize: 11, fill: "#52635B" }}
        interval={2}
        axisLine={{ stroke: "#DCE4E0" }}
        tickLine={false}
      />
      <YAxis
        width={76}
        domain={[0, (dataMax: number) => Number((Math.max(dataMax, 0.1) * 1.18).toFixed(2))]}
        tickFormatter={(value: number) => `${value} kW`}
        tick={{ fontSize: 11, fill: "#52635B" }}
        axisLine={false}
        tickLine={false}
      />
      <Tooltip
        content={
          <HourlyCurveTooltip
            householdId={household.household_id}
            segmentLabel={household.segment_label}
            personalPeakLabel={personalPeakLabel}
          />
        }
      />
      <Legend
        verticalAlign="top"
        align="right"
        wrapperStyle={{ fontSize: "12px", paddingBottom: "26px" }}
        formatter={(value) =>
          value === "kw"
            ? `Hogar ${household.household_id} (kW)`
            : value === "segmentAvgKw"
              ? "Promedio segmento (kW)"
              : "Anomalía detectada"
        }
      />
      <Line
        type="monotone"
        dataKey="segmentAvgKw"
        stroke="#697B72"
        strokeWidth={1.9}
        strokeDasharray="5 4"
        dot={false}
        isAnimationActive={animate}
        animationDuration={350}
      />
      <Area
        type="monotone"
        dataKey="kw"
        stroke="#008F4C"
        strokeWidth={2.4}
        fill="#008F4C"
        fillOpacity={0.12}
        dot={false}
        isAnimationActive={animate}
        animationDuration={350}
      />
      {hasRecurrentAnomalies && (
        <Scatter
          dataKey="anomalyKw"
          fill="#C94A38"
          stroke="#FFFFFF"
          strokeWidth={2}
          tooltipType="none"
          isAnimationActive={animate}
          animationDuration={350}
        />
      )}
    </>
  );

  return (
    <section
      id="curva-24h"
      data-has-recurrent-anomalies={String(hasRecurrentAnomalies)}
      className="rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 print:p-4 shadow-[var(--shadow-card)] print-break-avoid"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5 print:mb-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <h2 className="text-base sm:text-lg font-bold text-ink">
              Curva horaria 24h del hogar vs. promedio de su segmento
            </h2>
            <ConceptHintButton conceptId="z_mad_anomaly" sectionId="hogar_curva" />
          </div>
          <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
            Comparativa de potencia promedio horaria (kW) con espectro completo 24h, ventana punta
            del SIN y franjas donde el medidor AMI detectó anomalías recurrentes (≥ 3%, MAD).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {personalPeakLabel && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-epm-tint border border-[#CBE5D6] px-2.5 py-1 font-semibold text-epm-deep tabular-nums">
              Pico personal 24h: {personalPeakLabel}
              {household.personal_peak_kw !== null &&
                household.personal_peak_kw !== undefined &&
                ` (${formatDec2(household.personal_peak_kw)} kW)`}
              {regimeText
                ? ` · ${regimeText}`
                : personalPeakInSinWindow
                  ? " · En punta SIN"
                  : " · Fuera de punta SIN"}
            </span>
          )}
          <span className="inline-flex items-center gap-1.5 rounded-full bg-peak-tint border border-[#EBD282] px-2.5 py-1 font-semibold text-[#6F4F00]">
            Ventana punta {peakWindowText}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-risk-high-bg border border-risk-high-border px-2.5 py-1 font-semibold text-risk-high tabular-nums">
            {formatInt(anomalyTotal)}{" "}
            {anomalyTotal === 1 ? "anomalía severa" : "anomalías severas"}
            {household.days_observed != null && ` · en ${formatInt(household.days_observed)} días`}
          </span>
        </div>
      </div>

      <div className="h-[350px] sm:h-[370px] min-h-[300px] w-full no-print">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 38, right: 20, left: 4, bottom: 8 }}>
            {renderChartLayers(shouldAnimateCharts())}
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      <div className="print-only print-chart-box w-full overflow-hidden" aria-hidden="true">
        <ComposedChart
          width={640}
          height={235}
          data={chartData}
          margin={{ top: 34, right: 20, left: 4, bottom: 8 }}
        >
          {renderChartLayers(false)}
        </ComposedChart>
      </div>

      {household.anomalies.length > 0 && (
        <div className="mt-4 pt-4 border-t border-border-epm space-y-3 print:mt-3 print:pt-3 print:space-y-2">
          <h3 className="text-xs font-bold uppercase tracking-wide text-ink-muted">
            Eventos más severos (top 6 por |Z-MAD|)
          </h3>
          <div className="grid sm:grid-cols-2 lg:grid-cols-3 print:grid-cols-2 gap-3 print:gap-2.5">
            {household.anomalies.slice(0, 6).map((an) => (
              <div
                key={`${an.timestamp}-${an.hour}`}
                className="rounded-xl border border-border-epm bg-canvas p-3 flex items-start gap-2.5 text-xs"
              >
                <AlertCircle className="size-4 text-risk-high shrink-0 mt-0.5" aria-hidden="true" />
                <div className="space-y-0.5">
                  <p className="font-bold text-ink tabular-nums">
                    {formatAnomalyTimestamp(an.timestamp)} · {formatDec2(an.observed_kwh)} kW
                  </p>
                  <p className="text-[11px] text-ink-muted tabular-nums">
                    Esperado: {formatDec2(an.expected_kwh)} kW · Z-MAD: {formatDec1(an.z_score)}
                  </p>
                  <p className="text-ink-muted leading-snug">{an.reason}</p>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
