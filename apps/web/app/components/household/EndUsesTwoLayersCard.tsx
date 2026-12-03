import { ArrowRight, Info, Layers } from "lucide-react";
import { m } from "motion/react";
import { Cell, Pie, PieChart, Tooltip } from "recharts";
import { ConceptHintButton } from "~/components/ConceptGlossary";
import type { EndUsesTwoLayers, RecommendationItem } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatInt } from "~/lib/format";
import { EASE_EXECUTIVE, shouldAnimateCharts } from "~/lib/motion";

const LAYER1_ITEMS = [
  {
    key: "carga_base_pct" as const,
    kwhKey: "carga_base_kwh_month" as const,
    copKey: "carga_base_cop_month" as const,
    label: "Carga base nocturna (00:00–05:00)",
    color: "#1F5E43",
  },
  {
    key: "bloque_diurno_pct" as const,
    kwhKey: "bloque_diurno_kwh_month" as const,
    copKey: "bloque_diurno_cop_month" as const,
    label: "Bloque diurno (06:00–17:00)",
    color: "#2E7D5F",
  },
  {
    key: "pico_nocturno_pct" as const,
    kwhKey: "pico_nocturno_kwh_month" as const,
    copKey: "pico_nocturno_cop_month" as const,
    label: "Pico vespertino-nocturno (18:00–23:59)",
    color: "#E5B82E",
  },
  {
    key: "componente_reactiva_o_picos_pct" as const,
    kwhKey: "componente_reactiva_o_picos_kwh_month" as const,
    copKey: "componente_reactiva_o_picos_cop_month" as const,
    label: "Componente reactiva / picos (medición AMI)",
    color: "#8FA398",
  },
];

const SIGNAL_STATUS_LABELS: Record<string, string> = {
  detectada: "Señal marcada",
  moderada: "Señal moderada",
  sin_medicion_reactiva: "Sin medición reactiva",
  sin_excedente_solar: "Sin excedente solar",
  sin_cobertura: "Sin cobertura",
};

interface EndUsesTwoLayersCardProps {
  endUses: EndUsesTwoLayers;
  recommendations?: RecommendationItem[];
  onJumpToRelief?: () => void;
}

export function EndUsesTwoLayersCard({
  endUses,
  recommendations = [],
  onJumpToRelief,
}: EndUsesTwoLayersCardProps) {
  const layer1 = endUses.layer_1_measured;
  const layer1Total = Math.round(
    layer1.carga_base_pct +
      layer1.bloque_diurno_pct +
      layer1.pico_nocturno_pct +
      layer1.componente_reactiva_o_picos_pct,
  );
  const totalLayer1Kwh = LAYER1_ITEMS.reduce((acc, item) => acc + (layer1[item.kwhKey] ?? 0), 0);
  const donutSlices = LAYER1_ITEMS.map((item) => ({
    key: item.key,
    name: item.label,
    value: Math.max(0, layer1[item.key] ?? 0),
    kwh: layer1[item.kwhKey] ?? 0,
    cop: layer1[item.copKey] ?? 0,
    color: item.color,
  })).filter((slice) => slice.value > 0);
  const chartSlices =
    donutSlices.length > 0
      ? donutSlices
      : [{ key: "empty", name: "Sin medición", value: 100, kwh: 0, cop: 0, color: "#DCE4E0" }];

  return (
    <section
      id="usos-finales"
      className="grid lg:grid-cols-12 gap-5 print:gap-3 items-stretch print-break-avoid"
    >
      <div className="lg:col-span-6 rounded-2xl border border-border-epm bg-surface p-5 print:p-4 space-y-4 print:space-y-3 flex flex-col justify-between shadow-[var(--shadow-card)]">
        <div>
          <div className="flex items-center gap-1.5">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-epm-tint text-epm-deep border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold">
              <Layers className="size-3.5" aria-hidden="true" />
              Capa 1 — Medido en medidor AMI ({layer1Total}%)
            </span>
            <ConceptHintButton conceptId="layer1_ami" sectionId="hogar_usos" />
          </div>
          <h2 className="text-base font-bold text-ink mt-2">
            Desagregación directa de energía medida
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            Valores calculados directamente sobre los bloques horarios 24h medidos por el medidor AMI.
          </p>
        </div>

        <div
          className="relative mx-auto h-[210px] w-[210px] print:h-[196px] print:w-[196px]"
          role="img"
          aria-label={`Distribución AMI 100%: base ${layer1.carga_base_pct}%, diurno ${layer1.bloque_diurno_pct}%, punta ${layer1.pico_nocturno_pct}%, reactiva/picos ${layer1.componente_reactiva_o_picos_pct}%`}
        >
          <PieChart width={210} height={210} className="max-w-full h-auto">
            <Pie
              data={chartSlices}
              dataKey="value"
              nameKey="name"
              cx="50%"
              cy="50%"
              innerRadius={58}
              outerRadius={84}
              paddingAngle={chartSlices.length > 1 ? 2 : 0}
              stroke="none"
              isAnimationActive={shouldAnimateCharts()}
            >
              {chartSlices.map((slice) => (
                <Cell key={slice.key} fill={slice.color} />
              ))}
            </Pie>
            <Tooltip
              contentStyle={CHART_TOOLTIP_STYLE}
              formatter={(value, _name, item) => {
                const payload = item?.payload as
                  | { name?: string; kwh?: number; cop?: number }
                  | undefined;
                const pctText = `${formatDec1(Number(value))}%`;
                const detail =
                  payload && (payload.kwh ?? 0) > 0
                    ? `${pctText} · ${formatDec1(payload.kwh ?? 0)} kWh · ${formatCop(payload.cop ?? 0)}/mes`
                    : pctText;
                return [detail, payload?.name ?? "Bloque AMI"];
              }}
            />
          </PieChart>
          <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
            <span className="text-2xl font-extrabold text-ink tabular-nums leading-none">
              {layer1Total}%
            </span>
            <span className="text-[11px] font-medium text-ink-muted mt-1 tabular-nums">
              {totalLayer1Kwh > 0 ? `${formatDec1(totalLayer1Kwh)} kWh/mes` : "Medición AMI"}
            </span>
          </div>
        </div>

        <ul className="divide-y divide-border-epm text-sm">
          {LAYER1_ITEMS.map((item) => {
            const blockKwh = layer1[item.kwhKey] ?? 0;
            const blockCop = layer1[item.copKey] ?? 0;
            return (
              <li key={item.key} className="py-2.5 flex items-center justify-between gap-3">
                <span className="flex items-center gap-2.5 text-ink min-w-0">
                  <span
                    className="size-3 rounded-xs shrink-0"
                    style={{ backgroundColor: item.color }}
                    aria-hidden="true"
                  />
                  <span className="text-xs sm:text-sm font-medium min-w-0">{item.label}</span>
                </span>
                <span className="text-end tabular-nums shrink-0">
                  <span className="block font-bold text-ink">{formatDec1(layer1[item.key])}%</span>
                  {(blockKwh > 0 || blockCop > 0) && (
                    <span className="block text-[11px] text-ink-muted">
                      {formatDec1(blockKwh)} kWh · {formatCop(blockCop)}/mes
                    </span>
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      </div>

      <div className="lg:col-span-6 rounded-2xl border border-dashed border-[#B7C7BF] bg-canvas p-5 print:p-4 space-y-4 print:space-y-3 flex flex-col justify-between">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5">
              <span className="inline-flex items-center gap-1.5 rounded-full bg-surface text-ink-muted border border-border-epm px-2.5 py-0.5 text-xs font-semibold">
                <Info className="size-3.5 text-epm-mid" aria-hidden="true" />
                Capa 2 — Estimación orientativa sin submedición
              </span>
              <ConceptHintButton conceptId="layer2_nilm" sectionId="hogar_usos" align="end" />
            </div>
            <span className="inline-flex items-center rounded-full bg-epm-tint text-epm-deep border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold tabular-nums">
              Coherencia con curva: {formatInt(Math.round((endUses.coherence_score ?? 0) * 100))}%
            </span>
          </div>
          <h2 className="text-base font-bold text-ink mt-2">
            ¿En qué se estaría yendo tu factura? (5 señales del medidor)
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">{endUses.methodology_note}</p>
        </div>

        <ul className="grid sm:grid-cols-2 print:grid-cols-2 gap-2.5 print:gap-2">
          {endUses.layer_2_orientative.map((item, idx) => {
            const isOddLast =
              endUses.layer_2_orientative.length % 2 === 1 &&
              idx === endUses.layer_2_orientative.length - 1;
            const linkedOffers = recommendations.filter(
              (rec) => rec.linked_nilm_signal_key === item.key,
            );
            return (
              <li
                key={item.key}
                className={`rounded-xl bg-surface border border-border-epm p-3 space-y-1.5 min-w-0 ${
                  isOddLast ? "sm:col-span-2" : ""
                }`}
              >
                <div className="flex items-start justify-between gap-2 text-xs">
                  <span className="font-semibold text-ink leading-snug min-w-0">{item.label}</span>
                  <span className="font-bold text-epm-deep tabular-nums shrink-0 whitespace-nowrap">
                    {item.min_pct}%–{item.max_pct}%
                  </span>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-ink-muted tabular-nums">
                  <span>
                    {item.max_pct > 0
                      ? `${formatDec1(item.estimated_kwh_min ?? 0)}–${formatDec1(item.estimated_kwh_max ?? 0)} kWh · ≈ ${formatCop(item.estimated_cop_min ?? 0)}–${formatCop(item.estimated_cop_max ?? 0)}`
                      : "Sin aporte significativo"}
                  </span>
                  <span className="rounded-full bg-canvas border border-border-epm px-2 py-0.5 font-medium text-ink-muted">
                    {SIGNAL_STATUS_LABELS[item.signal_status ?? "moderada"] ?? item.signal_status}
                  </span>
                </div>
                <div className="relative h-1.5 w-full rounded-full bg-subtle overflow-hidden">
                  <m.div
                    className="absolute top-0 bottom-0 rounded-full bg-epm-mid/65"
                    initial={{ left: "0%", width: "0%" }}
                    animate={{
                      left: `${item.min_pct}%`,
                      width: `${item.max_pct > 0 ? Math.max(6, item.max_pct - item.min_pct) : 0}%`,
                    }}
                    transition={{ duration: 0.45, ease: EASE_EXECUTIVE }}
                  />
                </div>
                {linkedOffers.length > 0 && (
                  <div className="pt-1 flex flex-wrap gap-1.5">
                    {linkedOffers.map((offer) => (
                      <button
                        key={offer.offer_id}
                        type="button"
                        onClick={onJumpToRelief}
                        aria-label={`Activa oferta EPM: ${offer.title} para ${item.label}`}
                        className="inline-flex min-h-6 items-center gap-1 rounded-xl border border-[#CBE5D6] bg-epm-tint px-2.5 py-1 text-[11px] font-semibold leading-snug text-epm-deep hover:bg-[#D8EFE2] transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-epm-primary min-w-0 text-start"
                      >
                        <span className="min-w-0 break-words">Oferta EPM: {offer.title}</span>
                        <ArrowRight className="size-3 shrink-0" aria-hidden="true" />
                      </button>
                    ))}
                  </div>
                )}
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
