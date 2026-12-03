import type { CSSProperties } from "react";

export const CHART_TOOLTIP_STYLE: CSSProperties = {
  backgroundColor: "#FFFFFF",
  borderColor: "#DCE4E0",
  borderRadius: "10px",
  fontSize: "12px",
};

export function formatHourLabel(hour: number): string {
  return `${String(hour).padStart(2, "0")}:00`;
}

export function getPeakWindowMeta(peakHours: number[] | undefined | null): {
  peakStartLabel: string;
  peakEndLabel: string;
  peakWindowText: string;
} {
  const hours = peakHours && peakHours.length > 0 ? peakHours : [18, 19, 20, 21];
  const minH = Math.min(...hours);
  const maxH = Math.max(...hours);
  const peakStartLabel = formatHourLabel(minH);
  const peakEndLabel = formatHourLabel(maxH);
  const peakWindowText = `${peakStartLabel}–${formatHourLabel(maxH + 1)}`;
  return { peakStartLabel, peakEndLabel, peakWindowText };
}

export function getIceColor(score: number | null | undefined): string {
  if (score === null || score === undefined || !Number.isFinite(score)) {
    return "#8FA398";
  }
  if (score >= 75) return "#1F5E43";
  if (score >= 50) return "#008F4C";
  return "#E5B82E";
}
