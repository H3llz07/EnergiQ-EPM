const copFormatter = new Intl.NumberFormat("es-CO", {
  style: "currency",
  currency: "COP",
  maximumFractionDigits: 0,
});

const intFormatter = new Intl.NumberFormat("es-CO", {
  maximumFractionDigits: 0,
});

const dec1Formatter = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 1,
  maximumFractionDigits: 1,
});

const dec2Formatter = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

const dec3Formatter = new Intl.NumberFormat("es-CO", {
  minimumFractionDigits: 3,
  maximumFractionDigits: 3,
});

export function formatCop(value: number): string {
  return copFormatter.format(Math.round(value));
}

export function formatCopCompact(value: number): string {
  const abs = Math.abs(value);
  if (abs >= 1_000_000) {
    return `$ ${dec1Formatter.format(value / 1_000_000)} M`;
  }
  return formatCop(value);
}

export function formatInt(value: number): string {
  return intFormatter.format(Math.round(value));
}

export function formatDec1(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "N/D";
  }
  return dec1Formatter.format(value);
}

export function formatDec2(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "N/D";
  }
  return dec2Formatter.format(value);
}

export function formatDec3(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) {
    return "N/D";
  }
  return dec3Formatter.format(value);
}

export function formatPct(value: number, decimals = 0): string {
  if (decimals === 1) return `${dec1Formatter.format(value)}%`;
  return `${intFormatter.format(Math.round(value))}%`;
}

export function getIceQualitativeLabel(ice: number | null | undefined): {
  label: string;
  tone: "high" | "medium" | "low";
} {
  if (ice === null || ice === undefined || !Number.isFinite(ice)) {
    return { label: "Cobertura insuficiente", tone: "low" };
  }
  if (ice >= 75) return { label: "Desempeño eficiente", tone: "high" };
  if (ice >= 55) return { label: "Oportunidad moderada", tone: "medium" };
  return { label: "Prioridad de optimización", tone: "low" };
}
