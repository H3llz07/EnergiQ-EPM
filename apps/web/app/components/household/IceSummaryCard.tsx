import { m } from "motion/react";
import { ConceptHintButton } from "~/components/ConceptGlossary";
import { getSegmentVisual } from "~/config/segments";
import type { HouseholdDetailResponse } from "~/lib/api/client";
import { getIceColor, getPeakWindowMeta } from "~/lib/chart-helpers";
import { formatDec1, formatInt, getIceQualitativeLabel } from "~/lib/format";
import { EASE_EXECUTIVE } from "~/lib/motion";

interface IceSummaryCardProps {
  household: HouseholdDetailResponse;
}

export function IceSummaryCard({ household }: IceSummaryCardProps) {
  const segmentMeta = getSegmentVisual(household.segment, household.segment_label);
  const iceQual = getIceQualitativeLabel(household.ice_score);
  const { peakWindowText } = getPeakWindowMeta(household.peak_hours);
  const hasCalidadElectrica = household.subindices.calidad_electrica != null;

  const subIndexCards = [
    {
      label: "Forma de curva y punta",
      weight: hasCalidadElectrica ? "35%" : "41%",
      value: household.subindices.curva_punta ?? null,
      hint: `Desempeño frente a concentración en ventana ${peakWindowText}.`,
    },
    {
      label: "Estabilidad diaria",
      weight: hasCalidadElectrica ? "25%" : "29%",
      value: household.subindices.estabilidad ?? null,
      hint:
        (household.subindices.estabilidad ?? 0) >= 70
          ? "Patrón horario consistente entre días."
          : "Variaciones marcadas entre jornadas.",
    },
    {
      label: "Carga base nocturna",
      weight: hasCalidadElectrica ? "25%" : "30%",
      value: household.subindices.carga_base ?? null,
      hint: "Evaluación de consumo continuo en madrugada (00:00–05:00).",
    },
    {
      label: "Calidad eléctrica",
      weight: hasCalidadElectrica ? "15%" : "N/A",
      value: household.subindices.calidad_electrica ?? null,
      hint: hasCalidadElectrica
        ? "Basado en factor de potencia y estabilidad de tensión AMI."
        : "Subíndice desactivado automáticamente (sin columnas de reactiva/voltaje).",
    },
  ];

  return (
    <div className="lg:col-span-8 rounded-2xl border border-border-epm bg-surface p-5 sm:p-6 print:p-4 shadow-[var(--shadow-card)] flex flex-col justify-between gap-5 print:gap-3">
      <div className="flex flex-wrap print:flex-nowrap items-start justify-between gap-4 pb-4 print:pb-3 border-b border-border-epm">
        <div className="space-y-1.5 min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <h2 className="text-base sm:text-lg font-bold text-ink">
              Índice de Comportamiento Energético (ICE)
            </h2>
            <ConceptHintButton conceptId="ice" sectionId="hogar_resumen" />
            <span
              className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold"
              style={{ backgroundColor: segmentMeta.badgeBg, color: segmentMeta.badgeText }}
            >
              {household.segment_label}
            </span>
            {household.peer_group && (
              <span className="inline-flex items-center gap-1 rounded-full border border-border-epm bg-canvas px-2.5 py-0.5 text-[11px] font-medium text-ink-muted">
                <span>Grupo par: {household.peer_group}</span>
                <ConceptHintButton conceptId="peer_group" sectionId="hogar_resumen" />
              </span>
            )}
          </div>
          <p className="text-xs text-ink-muted">
            Medición exclusiva de desempeño horario AMI · Consumo actual:{" "}
            <strong className="text-ink tabular-nums">
              {formatInt(household.monthly_kwh)} kWh/mes
            </strong>
          </p>
        </div>

        <div className="flex items-baseline gap-2 bg-canvas border border-border-epm rounded-xl px-4 py-2.5 shrink-0">
          <span className="text-4xl font-extrabold text-ink tabular-nums leading-none">
            {formatDec1(household.ice_score)}
          </span>
          <div className="flex flex-col">
            <span className="text-xs font-semibold text-ink-muted tabular-nums">
              {household.ice_score !== null ? "/ 100" : "Sin ICE"}
            </span>
            <span className="text-[11px] font-semibold text-epm-deep">{iceQual.label}</span>
          </div>
        </div>
      </div>

      <div className="grid sm:grid-cols-2 print:grid-cols-2 gap-4 print:gap-2.5">
        {subIndexCards.map((sub) => (
          <div
            key={sub.label}
            className="rounded-xl border border-border-epm bg-canvas/60 p-3.5 print:p-2.5 space-y-2 print:space-y-1.5"
          >
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-ink">
                {sub.label} <span className="font-normal text-ink-muted">({sub.weight})</span>
              </span>
              <span className="font-bold text-ink tabular-nums">
                {sub.value !== null ? `${formatDec1(sub.value)}/100` : "No disponible"}
              </span>
            </div>
            <div className="h-2 w-full rounded-full bg-border-epm overflow-hidden">
              <m.div
                className="h-full rounded-full"
                initial={{ width: 0 }}
                animate={{ width: `${sub.value ?? 0}%` }}
                transition={{ duration: 0.45, ease: EASE_EXECUTIVE }}
                style={{
                  backgroundColor: getIceColor(sub.value),
                }}
              />
            </div>
            <p className="text-xs text-ink-muted">{sub.hint}</p>
          </div>
        ))}
      </div>

      <p className="text-[11px] text-ink-muted leading-relaxed">
        Puntajes relativos al grupo par (<strong>{household.peer_group}</strong>) con suavizado
        estadístico en extremos (P5–P95).
      </p>
    </div>
  );
}
