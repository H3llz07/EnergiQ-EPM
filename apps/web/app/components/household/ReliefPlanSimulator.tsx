import { Check, Sun } from "lucide-react";
import { m } from "motion/react";
import { ConceptHintButton } from "~/components/ConceptGlossary";
import { useAnimatedNumber } from "~/hooks/useAnimatedNumber";
import type {
  HouseholdDetailResponse,
  HouseholdSimulationResponse,
} from "~/lib/api/client";
import { getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatDec2 } from "~/lib/format";
import { SPRING_SNAPPY } from "~/lib/motion";

interface ReliefPlanSimulatorProps {
  household: HouseholdDetailResponse;
  selectedOfferIds: string[];
  simResult: HouseholdSimulationResponse | null;
  onToggleOffer: (offerId: string) => void;
  onSelectZeroCostOnly?: () => void;
}

export function ReliefPlanSimulator({
  household,
  selectedOfferIds,
  simResult,
  onToggleOffer,
  onSelectZeroCostOnly,
}: ReliefPlanSimulatorProps) {
  const { peakWindowText } = getPeakWindowMeta(household.peak_hours);
  const nilmLabelsByKey = new Map(
    household.end_uses.layer_2_orientative.map((item) => [item.key, item.label]),
  );
  const hasZeroCostOffers = household.recommendations.some((rec) => rec.estimated_cost_cop === 0);
  const animatedSavingCop = useAnimatedNumber(simResult?.saving_cop_month ?? 0);
  const animatedNewBill = useAnimatedNumber(simResult?.new_estimated_bill_cop ?? 0);
  const animatedProjectedIce = useAnimatedNumber(
    simResult?.projected_ice_score ?? household.ice_score ?? 0,
  );
  const animatedCollectiveMw = useAnimatedNumber(simResult?.collective_mw_if_adopted ?? 0);

  return (
    <section
      id="simulador-acciones"
      className="lg:col-span-7 rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 print:p-3 space-y-5 print:space-y-2 shadow-[var(--shadow-card)] print-break-avoid"
    >
      <div>
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base sm:text-lg font-bold text-ink">
              Tu plan de alivio mensual (hasta 3 acciones priorizadas)
            </h2>
            <ConceptHintButton conceptId="vpp_portfolio" sectionId="hogar_alivio" />
            <ConceptHintButton conceptId="overlap_damping" sectionId="hogar_alivio" />
            <ConceptHintButton conceptId="payback_zero_cost" sectionId="hogar_alivio" />
          </div>
          {hasZeroCostOffers && onSelectZeroCostOnly && (
            <button
              type="button"
              onClick={onSelectZeroCostOnly}
              className="no-print inline-flex items-center gap-1 rounded-full border border-[#CBE5D6] bg-epm-tint px-3 py-1 text-[11px] font-semibold text-epm-deep hover:bg-epm-primary hover:text-white transition-colors"
            >
              <span>Activar solo inversión $0</span>
            </button>
          )}
        </div>
        <p className="text-xs sm:text-sm text-ink-muted mt-0.5">
          Activa o desactiva acciones según las señales de tu hogar para simular tu nueva factura y
          aporte ante El Niño.
        </p>
      </div>

      <div className="grid sm:grid-cols-3 print:grid-cols-3 gap-3 print:gap-2 rounded-xl bg-canvas border border-border-epm p-4 print:p-2.5">
        <div>
          <p className="text-xs text-ink-muted">Alivio estimado / mes</p>
          <p className="mt-1 text-xl font-bold text-epm-primary tabular-nums">
            {simResult ? formatCop(animatedSavingCop) : "—"}
          </p>
          <p className="text-xs text-ink-muted tabular-nums">
            {simResult
              ? `Nueva factura ≈ ${formatCop(animatedNewBill)}`
              : "Calculando..."}
          </p>
        </div>

        <div className="sm:border-s sm:border-border-epm sm:ps-3">
          <p className="text-xs text-ink-muted">Mejora proyectada</p>
          <p className="mt-1 text-xl font-bold text-ink tabular-nums">
            {simResult
              ? `ICE ${formatDec1(animatedProjectedIce)}`
              : "—"}
          </p>
          <p className="text-xs text-ink-muted tabular-nums">
            {simResult
              ? `Riesgo mora ≈ ${formatDec1((simResult.projected_delinquency_probability ?? 0) * 100)}%`
              : `Ventana ${peakWindowText}`}
          </p>
        </div>

        <div className="sm:border-s sm:border-border-epm sm:ps-3">
          <p className="text-xs font-medium text-[#7A5600] flex items-center gap-1">
            <Sun className="size-3.5 shrink-0" aria-hidden="true" />
            <span>Aporte colectivo El Niño</span>
          </p>
          <p className="mt-1 text-xl font-bold text-ink tabular-nums">
            {simResult ? `${formatDec1(animatedCollectiveMw)} MW` : "—"}
          </p>
          <p className="text-[11px] text-ink-muted tabular-nums">
            {simResult ? `${formatDec2(simResult.peak_reduction_kw)} kW en punta` : "Cohorte EPM"}
          </p>
        </div>
      </div>

      {household.recommendations.length === 0 ? (
        <div className="rounded-xl border border-dashed border-border-epm bg-canvas p-5 text-center text-xs text-ink-muted">
          Este hogar no registra recomendaciones activas porque su cobertura horaria es insuficiente
          o su consumo medido es nulo.
        </div>
      ) : (
        <div className="space-y-2.5 print:space-y-1.5">
          {household.recommendations.map((action) => {
            const checked = selectedOfferIds.includes(action.offer_id);
            const nilmLabel = action.linked_nilm_signal_key
              ? (nilmLabelsByKey.get(action.linked_nilm_signal_key) ?? action.linked_nilm_signal_key)
              : null;
            return (
              <label
                key={action.offer_id}
                className={`flex items-start gap-3.5 print:gap-2.5 rounded-xl border p-4 print:p-2.5 cursor-pointer transition-colors duration-150 ${
                  checked
                    ? "border-epm-primary bg-epm-tint/35"
                    : "border-border-epm bg-surface hover:bg-canvas"
                }`}
              >
                <span className="pt-0.5">
                  <input
                    type="checkbox"
                    checked={checked}
                    onChange={() => onToggleOffer(action.offer_id)}
                    className="peer sr-only"
                  />
                  <m.span
                    aria-hidden="true"
                    animate={{ scale: checked ? 1 : 0.95 }}
                    transition={SPRING_SNAPPY}
                    className={`size-5 rounded-md border flex items-center justify-center transition-colors peer-focus-visible:outline-2 peer-focus-visible:outline-offset-2 peer-focus-visible:outline-epm-primary ${
                      checked
                        ? "bg-epm-primary border-epm-primary text-white"
                        : "bg-surface border-[#B7C7BF]"
                    }`}
                  >
                    {checked && <Check className="size-3.5" strokeWidth={2.6} />}
                  </m.span>
                </span>
                <span className="flex-1 min-w-0 space-y-1.5 print:space-y-1">
                  <span className="flex flex-wrap items-center justify-between gap-2">
                    <span className="text-sm font-bold text-ink">{action.title}</span>
                    <span className="text-xs font-bold text-epm-primary tabular-nums whitespace-nowrap">
                      {formatDec1(action.saving_kwh_month)} kWh ·{" "}
                      {formatCop(action.saving_cop_month)}/mes
                    </span>
                  </span>
                  <span className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    {nilmLabel && (
                      <span
                        data-nilm-link={action.linked_nilm_signal_key}
                        className="rounded-full bg-epm-tint border border-[#CBE5D6] text-epm-deep px-2 py-0.5 font-semibold"
                      >
                        Señal NILM: {nilmLabel}
                      </span>
                    )}
                    {action.trigger_signal_label && (
                      <span className="rounded-full bg-subtle text-epm-deep px-2 py-0.5 font-semibold">
                        {action.trigger_signal_label}
                      </span>
                    )}
                    <span className="rounded-full bg-canvas border border-border-epm px-2 py-0.5 font-medium text-ink-muted tabular-nums">
                      {action.estimated_cost_cop === 0
                        ? "Inversión $0 · Retorno inmediato"
                        : action.saving_cop_month > 0
                          ? `Inversión ref. ${formatCop(action.estimated_cost_cop)} · Payback ≈ ${Math.ceil(action.estimated_cost_cop / action.saving_cop_month)} meses`
                          : `Inversión ref. ${formatCop(action.estimated_cost_cop)}`}
                    </span>
                  </span>
                  <span className="block text-xs text-ink-muted leading-relaxed">
                    {action.description}
                  </span>
                  <span className="block text-[11px] text-epm-deep">{action.rule_reason}</span>
                </span>
              </label>
            );
          })}
        </div>
      )}
    </section>
  );
}
