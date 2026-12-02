import { Info, Layers } from "lucide-react";
import { m } from "motion/react";
import type { EndUsesTwoLayers } from "~/lib/api/client";
import { formatCop, formatDec1, formatInt } from "~/lib/format";
import { EASE_EXECUTIVE } from "~/lib/motion";

const LAYER1_ITEMS = [
  { key: "carga_base_pct" as const, label: "Carga base nocturna (00:00–05:00)", color: "#1F5E43" },
  {
    key: "bloque_diurno_pct" as const,
    label: "Bloque diurno (06:00–17:00)",
    color: "#2E7D5F",
  },
  {
    key: "pico_nocturno_pct" as const,
    label: "Pico vespertino-nocturno (18:00–23:59)",
    color: "#E5B82E",
  },
  {
    key: "componente_reactiva_o_picos_pct" as const,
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
}

export function EndUsesTwoLayersCard({ endUses }: EndUsesTwoLayersCardProps) {
  const layer1 = endUses.layer_1_measured;
  const layer1Total = Math.round(
    layer1.carga_base_pct +
      layer1.bloque_diurno_pct +
      layer1.pico_nocturno_pct +
      layer1.componente_reactiva_o_picos_pct,
  );

  return (
    <section id="usos-finales" className="grid lg:grid-cols-12 gap-5 items-stretch print-break-avoid">
      <div className="lg:col-span-6 rounded-2xl border border-border-epm bg-surface p-5 space-y-4 flex flex-col justify-between shadow-[var(--shadow-card)]">
        <div>
          <span className="inline-flex items-center gap-1.5 rounded-full bg-epm-tint text-epm-deep border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold">
            <Layers className="size-3.5" aria-hidden="true" />
            Capa 1 — Medido en medidor AMI ({layer1Total}%)
          </span>
          <h2 className="text-base font-bold text-ink mt-2">
            Desagregación directa de energía medida
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">
            Valores calculados directamente sobre los bloques horarios 24h medidos por el medidor AMI.
          </p>
        </div>

        <div
          className="h-4 w-full rounded-full overflow-hidden flex border border-border-epm"
          role="img"
          aria-label={`Distribución AMI 100%: base ${layer1.carga_base_pct}%, diurno ${layer1.bloque_diurno_pct}%, punta ${layer1.pico_nocturno_pct}%, reactiva/picos ${layer1.componente_reactiva_o_picos_pct}%`}
        >
          {LAYER1_ITEMS.map((item) => (
            <m.div
              key={item.key}
              initial={{ width: 0 }}
              animate={{ width: `${layer1[item.key]}%` }}
              transition={{ duration: 0.45, ease: EASE_EXECUTIVE }}
              style={{ backgroundColor: item.color }}
              title={`${item.label}: ${layer1[item.key]}%`}
            />
          ))}
        </div>

        <ul className="divide-y divide-border-epm text-sm">
          {LAYER1_ITEMS.map((item) => (
            <li key={item.key} className="py-2.5 flex items-center justify-between gap-3">
              <span className="flex items-center gap-2.5 text-ink">
                <span
                  className="size-3 rounded-xs shrink-0"
                  style={{ backgroundColor: item.color }}
                  aria-hidden="true"
                />
                <span className="text-xs sm:text-sm font-medium">{item.label}</span>
              </span>
              <span className="font-bold text-ink tabular-nums">
                {formatDec1(layer1[item.key])}%
              </span>
            </li>
          ))}
        </ul>
      </div>

      <div className="lg:col-span-6 rounded-2xl border border-dashed border-[#B7C7BF] bg-canvas p-5 space-y-4 flex flex-col justify-between">
        <div>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 rounded-full bg-surface text-ink-muted border border-border-epm px-2.5 py-0.5 text-xs font-semibold">
              <Info className="size-3.5 text-epm-mid" aria-hidden="true" />
              Capa 2 — Estimación orientativa sin submedición
            </span>
            <span className="inline-flex items-center rounded-full bg-epm-tint text-epm-deep border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold tabular-nums">
              Coherencia con curva: {formatInt(Math.round((endUses.coherence_score ?? 0) * 100))}%
            </span>
          </div>
          <h2 className="text-base font-bold text-ink mt-2">
            ¿En qué se estaría yendo tu factura? (5 señales del medidor)
          </h2>
          <p className="text-xs text-ink-muted mt-0.5">{endUses.methodology_note}</p>
        </div>

        <ul className="grid sm:grid-cols-2 gap-2.5">
          {endUses.layer_2_orientative.map((item, idx) => {
            const isOddLast =
              endUses.layer_2_orientative.length % 2 === 1 &&
              idx === endUses.layer_2_orientative.length - 1;
            return (
              <li
                key={item.key}
                className={`rounded-xl bg-surface border border-border-epm p-3 space-y-1.5 ${
                  isOddLast ? "sm:col-span-2" : ""
                }`}
              >
                <div className="flex items-start justify-between gap-2 text-xs">
                  <span className="font-semibold text-ink leading-snug">{item.label}</span>
                  <span className="font-bold text-epm-deep tabular-nums shrink-0 whitespace-nowrap">
                    {item.min_pct}%–{item.max_pct}%
                  </span>
                </div>
                <div className="flex flex-wrap items-center justify-between gap-1.5 text-[11px] text-ink-muted tabular-nums">
                  <span>
                    {item.max_pct > 0
                      ? `≈ ${formatCop(item.estimated_cop_min ?? 0)}–${formatCop(item.estimated_cop_max ?? 0)}`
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
              </li>
            );
          })}
        </ul>
      </div>
    </section>
  );
}
