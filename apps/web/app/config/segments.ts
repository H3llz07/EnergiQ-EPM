export interface SegmentVisualMeta {
  id: string;
  label: string;
  color: string;
  badgeBg: string;
  badgeText: string;
}

export const SEGMENT_VISUALS: Record<string, SegmentVisualMeta> = {
  eficiente_estable: {
    id: "eficiente_estable",
    label: "Eficiente estable",
    color: "#008F4C",
    badgeBg: "#E9F5EE",
    badgeText: "#1F5E43",
  },
  pico_nocturno: {
    id: "pico_nocturno",
    label: "Pico nocturno marcado",
    color: "#D4A017",
    badgeBg: "#FDF7E2",
    badgeText: "#7A5600",
  },
  carga_base_elevada: {
    id: "carga_base_elevada",
    label: "Carga base elevada",
    color: "#2E7D5F",
    badgeBg: "#EBF4F0",
    badgeText: "#1F5E43",
  },
  consumo_irregular: {
    id: "consumo_irregular",
    label: "Consumo irregular",
    color: "#52635B",
    badgeBg: "#EEF2F0",
    badgeText: "#33423B",
  },
  sin_cobertura: {
    id: "sin_cobertura",
    label: "Cobertura insuficiente",
    color: "#697B72",
    badgeBg: "#F1F5F3",
    badgeText: "#52635B",
  },
};

export const SEGMENT_ORDER = [
  "eficiente_estable",
  "pico_nocturno",
  "carga_base_elevada",
  "consumo_irregular",
  "sin_cobertura",
] as const;

export function getSegmentVisual(segment: string, fallbackLabel?: string): SegmentVisualMeta {
  const known = SEGMENT_VISUALS[segment];
  if (known) return known;
  return {
    id: segment,
    label: fallbackLabel || segment,
    color: "#2E7D5F",
    badgeBg: "#EFF4F1",
    badgeText: "#1F5E43",
  };
}
