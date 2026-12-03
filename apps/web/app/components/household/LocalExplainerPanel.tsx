import { useId, useRef, type KeyboardEvent } from "react";
import { Sparkles } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import type { HouseholdExplainResponse, QuestionKey } from "~/lib/api/client";
import { SPRING_SNAPPY } from "~/lib/motion";

const QUESTION_CHIPS: Array<{ id: QuestionKey; label: string }> = [
  { id: "why_ice", label: "¿Por qué tengo este ICE?" },
  { id: "why_offers", label: "¿Por qué me sugieren estas acciones?" },
  { id: "el_nino_impact", label: "¿Cómo ayudo ante El Niño?" },
  { id: "tariff_shock", label: "¿Qué pasa si sube la tarifa?" },
];

const KEY_NUMBER_LABELS: Record<string, string> = {
  ice_score: "ICE actual (/100)",
  projected_ice_score: "ICE con plan (/100)",
  monthly_kwh: "Consumo mensual (kWh)",
  strongest_subindex: "Subíndice más alto",
  weakest_subindex: "Mayor oportunidad",
  saving_kwh_month: "Ahorro estimado (kWh/mes)",
  saving_cop_month: "Alivio factura (COP/mes)",
  offers_count: "Acciones priorizadas",
  peak_reduction_kw: "Alivio en punta (kW)",
  collective_mw_if_adopted: "Aporte colectivo (MW)",
  delinquency_pct: "Riesgo de atraso (%)",
  tariff_risk_score: "Índice riesgo tarifario",
  current_bill_cop: "Factura mensual (COP)",
  projected_bill_increase_cop: "Alza simulada (COP/mes)",
  personal_peak_hour: "Hora pico personal 24h",
  pico_personal_hora: "Hora pico personal 24h",
  personal_peak_kw: "Potencia pico personal (kW)",
  creg_meta_daily_kwh: "Meta diaria CREG (kWh/día)",
};

function formatKeyNumberValue(key: string, value: unknown): string {
  if (
    key === "personal_peak_hour" &&
    typeof value === "number" &&
    Number.isInteger(value) &&
    value >= 0 &&
    value <= 23
  ) {
    return `${String(value).padStart(2, "0")}:00`;
  }
  return String(value);
}

interface LocalExplainerPanelProps {
  activeChip: QuestionKey;
  onSelectChip: (chip: QuestionKey) => void;
  explainResult: HouseholdExplainResponse | null;
}

export function LocalExplainerPanel({
  activeChip,
  onSelectChip,
  explainResult,
}: LocalExplainerPanelProps) {
  const tabBaseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);

  const handleTabKeyDown = (idx: number, event: KeyboardEvent<HTMLButtonElement>) => {
    if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
    event.preventDefault();
    const delta = event.key === "ArrowRight" ? 1 : -1;
    const nextIdx = (idx + delta + QUESTION_CHIPS.length) % QUESTION_CHIPS.length;
    const nextChip = QUESTION_CHIPS[nextIdx];
    if (nextChip) {
      onSelectChip(nextChip.id);
      tabRefs.current[nextIdx]?.focus();
    }
  };

  return (
    <section
      id="explicador-local"
      className="rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 print:p-3 space-y-5 print:space-y-2 shadow-[var(--shadow-card)] print-break-avoid"
    >
      <div className="space-y-1.5">
        <div className="flex items-center gap-2">
          <Sparkles className="size-4 text-epm-primary shrink-0" aria-hidden="true" />
          <h2 className="text-base sm:text-lg font-bold text-ink">Explicador narrativo local</h2>
        </div>
        <p className="text-xs text-ink-muted">
          Motor determinista 100% local (sin llamadas externas; cifras trazables al perfil AMI).
        </p>
      </div>

      <div className="space-y-2 no-print">
        <div className="flex flex-wrap gap-2" role="tablist" aria-label="Preguntas del hogar">
          {QUESTION_CHIPS.map((chip, idx) => {
            const selected = activeChip === chip.id;
            const tabId = `${tabBaseId}-tab-${chip.id}`;
            const panelId = `${tabBaseId}-panel-${chip.id}`;
            return (
              <button
                key={chip.id}
                ref={(el) => {
                  tabRefs.current[idx] = el;
                }}
                id={tabId}
                type="button"
                role="tab"
                tabIndex={selected ? 0 : -1}
                aria-selected={selected}
                aria-controls={panelId}
                onClick={() => onSelectChip(chip.id)}
                onKeyDown={(e) => handleTabKeyDown(idx, e)}
                className={`relative overflow-hidden px-3 py-1.5 rounded-full text-xs font-semibold border text-start transition-[color,border-color,transform] duration-150 active:scale-[0.96] ${
                  selected
                    ? "text-white border-epm-deep"
                    : "bg-canvas text-ink border-border-epm hover:border-epm-mid"
                }`}
              >
                {selected && (
                  <m.span
                    layoutId="explainer-chip-pill"
                    transition={SPRING_SNAPPY}
                    aria-hidden="true"
                    className="absolute inset-0 bg-epm-deep rounded-full"
                  />
                )}
                <span className="relative z-10">{chip.label}</span>
              </button>
            );
          })}
        </div>
      </div>

      <div
        id={`${tabBaseId}-panel-${activeChip}`}
        role="tabpanel"
        aria-labelledby={`${tabBaseId}-tab-${activeChip}`}
        className="rounded-xl border border-border-epm bg-canvas p-4 print:p-3"
      >
        <AnimatePresence mode="wait">
          <m.div
            key={activeChip}
            initial={{ opacity: 0, y: 4 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: -4 }}
            transition={{ duration: 0.16 }}
            className="space-y-3 print:space-y-2"
          >
            <h3 className="text-sm font-bold text-epm-deep">
              {explainResult ? explainResult.headline : "Generando explicación trazable..."}
            </h3>
            <p className="text-xs sm:text-sm print:text-xs text-ink leading-relaxed print:leading-snug">
              {explainResult?.explanation ?? "Consultando métricas locales del hogar..."}
            </p>
            {explainResult && (
              <dl className="pt-2 border-t border-border-epm grid grid-cols-2 print:grid-cols-3 gap-2 print:gap-1.5 text-[11px] tabular-nums">
                {Object.entries(explainResult.key_numbers).map(([k, v]) => (
                  <div key={k} className="rounded-lg bg-surface border border-border-epm px-2.5 py-1.5 print:py-1">
                    <dt className="text-ink-muted leading-snug break-words">
                      {KEY_NUMBER_LABELS[k] ?? k}
                    </dt>
                    <dd className="font-bold text-ink mt-0.5">{formatKeyNumberValue(k, v)}</dd>
                  </div>
                ))}
              </dl>
            )}
          </m.div>
        </AnimatePresence>
      </div>
    </section>
  );
}
