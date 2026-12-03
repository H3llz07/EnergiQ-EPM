import type {
  HouseholdDetailResponse,
  HouseholdSimulationResponse,
  RecommendationItem,
} from "~/lib/api/client";
import { formatCop, formatDec1 } from "~/lib/format";

export interface AppPushPreview {
  categoryLabel: string;
  sendWindowLabel: string;
  title: string;
  body: string;
}

/** Compute the optimal notification hour (1h before personal 24h peak) and deterministic App EPM push preview. */
export function buildAppPushPreview(
  household: HouseholdDetailResponse,
  selectedOffers: RecommendationItem[],
  simResult: HouseholdSimulationResponse | null,
): AppPushPreview {
  const peakHour =
    household.personal_peak_hour !== null && household.personal_peak_hour !== undefined
      ? household.personal_peak_hour
      : null;
  const fallbackAnchor = household.peak_hours.length > 0 ? Math.min(...household.peak_hours) : 18;
  const sendHour = peakHour !== null ? (peakHour + 23) % 24 : (fallbackAnchor + 23) % 24;
  const sendStr = `${String(sendHour).padStart(2, "0")}:00`;
  const peakStr = peakHour !== null ? `${String(peakHour).padStart(2, "0")}:00` : "hora punta";
  const sendWindowLabel =
    peakHour !== null
      ? `Envío óptimo: ${sendStr} (1h antes de tu pico ${peakStr})`
      : `Envío óptimo: ${sendStr} (previo a punta SIN)`;

  const leadOffer = selectedOffers[0] ?? household.recommendations[0] ?? null;
  const savingCop = simResult?.saving_cop_month ?? leadOffer?.saving_cop_month ?? 0;
  const savingKwh = simResult?.saving_kwh_month ?? leadOffer?.saving_kwh_month ?? 0;
  const actionLabel =
    selectedOffers.length > 1
      ? `${selectedOffers.length} acciones seleccionadas`
      : (leadOffer?.title ?? "Plan de ahorro EPM");

  const cregBand = household.creg_101_120?.band;
  const isPrepagoIncluded = selectedOffers.some((o) => o.offer_id === "PREPAGO")
    || leadOffer?.offer_id === "PREPAGO";

  if (cregBand === "recargo_gt_110") {
    const ratioPct = household.creg_101_120?.ratio_pct ?? 110;
    const prepagoSuffix = isPrepagoIncluded
      ? " Con Energía Prepago quedas exento de recargo."
      : "";
    return {
      categoryLabel: "Alerta preventiva CREG 101 120",
      sendWindowLabel,
      title: `Evita recargo CREG antes de las ${peakStr}`,
      body: `Tu hogar registra ${Math.round(ratioPct)}% de su meta diaria. Activa ${actionLabel} antes de las ${sendStr} para ahorrar ${formatCop(savingCop)}/mes (${formatDec1(savingKwh)} kWh).${prepagoSuffix}`,
    };
  }

  if (household.tariff_risk.level === "alto") {
    return {
      categoryLabel: "Protección tarifaria preventiva",
      sendWindowLabel,
      title: `Protege tu factura EPM antes de tu pico (${peakStr})`,
      body: `Desplaza consumos fuera de ${peakStr} y activa ${actionLabel} para aliviar tu factura en ${formatCop(savingCop)}/mes (${formatDec1(savingKwh)} kWh).`,
    };
  }

  return {
    categoryLabel: "Optimización horaria 24h",
    sendWindowLabel,
    title: `Tip 24h EPM: optimiza tu pico de las ${peakStr}`,
    body: `Tu mayor consumo ocurre a las ${peakStr}. Con ${actionLabel} ahorras ${formatCop(savingCop)}/mes (${formatDec1(savingKwh)} kWh) y mejoras tu ICE.`,
  };
}
