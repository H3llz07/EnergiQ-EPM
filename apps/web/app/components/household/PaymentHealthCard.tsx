import { ShieldAlert } from "lucide-react";
import { RiskBadge } from "~/components/RiskBadge";
import type { TariffRiskSummary } from "~/lib/api/client";
import { formatCop, formatDec1, formatInt } from "~/lib/format";

interface PaymentHealthCardProps {
  tariffRisk: TariffRiskSummary;
}

export function PaymentHealthCard({ tariffRisk }: PaymentHealthCardProps) {
  return (
    <aside
      aria-label="Indicador separado de Salud de Pago y Riesgo Tarifario"
      className={`lg:col-span-4 rounded-2xl border p-5 sm:p-6 flex flex-col justify-between gap-4 ${
        tariffRisk.level === "alto"
          ? "border-risk-high-border bg-risk-high-bg/75"
          : tariffRisk.level === "medio"
            ? "border-risk-medium-border bg-risk-medium-bg/75"
            : "border-[#CBE5D6] bg-epm-tint/55"
      }`}
    >
      <div className="space-y-3">
        <div className="flex items-start justify-between gap-2">
          <div>
            <h2 className="text-base font-bold text-ink">Salud de Pago y Tarifa</h2>
            <p className="text-xs text-ink-muted mt-0.5">
              Modelo predictivo separado del ICE · Enfoque preventivo
            </p>
          </div>
          <ShieldAlert
            className={`size-5 shrink-0 ${
              tariffRisk.level === "alto"
                ? "text-risk-high"
                : tariffRisk.level === "medio"
                  ? "text-risk-medium"
                  : "text-epm-deep"
            }`}
            aria-hidden="true"
          />
        </div>

        <div className="flex items-center justify-between gap-2">
          <RiskBadge level={tariffRisk.level} />
          <span className="text-xs font-bold text-ink tabular-nums">
            Probabilidad de atraso: {formatDec1((tariffRisk.delinquency_probability ?? 0) * 100)}%
          </span>
        </div>

        <dl className="rounded-xl bg-surface border border-border-epm p-3.5 space-y-2.5 text-xs tabular-nums">
          <div className="flex items-center justify-between gap-2">
            <dt className="text-ink-muted">Factura mensual actual</dt>
            <dd className="font-bold text-ink">{formatCop(tariffRisk.current_bill_cop)}</dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-ink-muted">Impacto ante alza tarifaria</dt>
            <dd className="font-bold text-risk-high">
              +{formatCop(tariffRisk.projected_bill_increase_cop)}/mes
            </dd>
          </div>
          <div className="flex items-center justify-between gap-2">
            <dt className="text-ink-muted">Días máximos de mora</dt>
            <dd className="font-semibold text-ink">{formatInt(tariffRisk.days_overdue)} días</dd>
          </div>
        </dl>

        {(tariffRisk.risk_drivers ?? []).length > 0 && (
          <div className="space-y-1">
            <p className="text-[11px] font-semibold text-ink">Factores principales:</p>
            <ul className="space-y-1 text-xs text-ink-muted">
              {(tariffRisk.risk_drivers ?? []).map((driver) => (
                <li key={driver} className="flex items-start gap-1.5 leading-snug">
                  <span className="text-epm-deep font-bold">·</span>
                  <span>{driver}</span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>

      <p className="text-xs text-ink-muted leading-relaxed">
        Este indicador económico nunca penaliza tu puntaje ICE; orienta acciones sin costo para
        proteger tu factura.
      </p>
    </aside>
  );
}
