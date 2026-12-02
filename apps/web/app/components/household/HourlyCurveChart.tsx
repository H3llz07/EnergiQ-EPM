import { useMemo } from "react";
import { AlertCircle } from "lucide-react";
import {
  Area,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ReferenceArea,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import type { HouseholdDetailResponse } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE, getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatDec1, formatDec2 } from "~/lib/format";
import { shouldAnimateCharts } from "~/lib/motion";

interface HourlyCurveChartProps {
  household: HouseholdDetailResponse;
}

export function HourlyCurveChart({ household }: HourlyCurveChartProps) {
  const { peakStartLabel, peakEndLabel, peakWindowText } = getPeakWindowMeta(household.peak_hours);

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

  return (
    <section
      id="curva-24h"
      className="rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 shadow-[var(--shadow-card)] print-break-avoid"
    >
      <div className="flex flex-wrap items-start justify-between gap-3 mb-5">
        <div>
          <h2 className="text-base sm:text-lg font-bold text-ink">
            Curva horaria 24h del hogar vs. promedio de su segmento
          </h2>
          <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
            Comparativa de potencia promedio horaria (kW) con marcadores en franjas donde el medidor
            AMI detectó anomalías (MAD).
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="inline-flex items-center gap-1.5 rounded-full bg-peak-tint border border-[#EBD282] px-2.5 py-1 font-semibold text-[#6F4F00]">
            Ventana punta {peakWindowText}
          </span>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-risk-high-bg border border-risk-high-border px-2.5 py-1 font-semibold text-risk-high tabular-nums">
            {household.anomalies.length}{" "}
            {household.anomalies.length === 1 ? "anomalía detectada" : "anomalías detectadas"}
          </span>
        </div>
      </div>

      <div className="h-[285px] min-h-[240px] w-full print:h-[220px]">
        <ResponsiveContainer width="100%" height="100%">
          <ComposedChart data={chartData} margin={{ top: 10, right: 12, left: -12, bottom: 4 }}>
            <CartesianGrid strokeDasharray="3 3" stroke="#E5ECE8" vertical={false} />
            <ReferenceArea
              x1={peakStartLabel}
              x2={peakEndLabel}
              fill="#F2C94C"
              fillOpacity={0.22}
              stroke="#E5B82E"
              strokeOpacity={0.5}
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
              unit=" kW"
            />
            <Tooltip
              contentStyle={CHART_TOOLTIP_STYLE}
              formatter={(value, name) => {
                if (value === null || value === undefined) return ["—", name];
                const label =
                  name === "kw"
                    ? `Hogar ${household.household_id}`
                    : name === "segmentAvgKw"
                      ? `Promedio ${household.segment_label}`
                      : "Hora con anomalía";
                return [`${formatDec2(Number(value))} kW`, label];
              }}
            />
            <Legend
              verticalAlign="top"
              align="right"
              wrapperStyle={{ fontSize: "12px", paddingBottom: "8px" }}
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
              isAnimationActive={shouldAnimateCharts()}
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
              isAnimationActive={shouldAnimateCharts()}
              animationDuration={350}
            />
            <Scatter
              dataKey="anomalyKw"
              fill="#C94A38"
              stroke="#FFFFFF"
              strokeWidth={2}
              isAnimationActive={shouldAnimateCharts()}
              animationDuration={350}
            />
          </ComposedChart>
        </ResponsiveContainer>
      </div>

      {household.anomalies.length > 0 && (
        <div className="mt-4 pt-4 border-t border-border-epm grid sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {household.anomalies.slice(0, 6).map((an) => (
            <div
              key={`${an.timestamp}-${an.hour}`}
              className="rounded-xl border border-border-epm bg-canvas p-3 flex items-start gap-2.5 text-xs"
            >
              <AlertCircle className="size-4 text-risk-high shrink-0 mt-0.5" aria-hidden="true" />
              <div className="space-y-0.5">
                <p className="font-bold text-ink tabular-nums">
                  {an.timestamp} · {formatDec2(an.observed_kwh)} kW
                </p>
                <p className="text-[11px] text-ink-muted tabular-nums">
                  Esperado: {formatDec2(an.expected_kwh)} kW · Z-MAD: {formatDec1(an.z_score)}
                </p>
                <p className="text-ink-muted leading-snug">{an.reason}</p>
              </div>
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
