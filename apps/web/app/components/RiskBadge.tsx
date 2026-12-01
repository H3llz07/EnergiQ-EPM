import { AlertTriangle, ShieldAlert, ShieldCheck } from "lucide-react";
import type { RiskLevel } from "~/lib/api/client";

interface RiskBadgeProps {
  level: RiskLevel;
  compact?: boolean;
  className?: string;
}

const RISK_CONFIG: Record<
  RiskLevel,
  { label: string; shortLabel: string; classes: string; Icon: typeof ShieldCheck }
> = {
  bajo: {
    label: "Riesgo bajo",
    shortLabel: "Bajo",
    classes: "bg-[#E9F5EE] text-[#1F5E43] border-[#CBE5D6]",
    Icon: ShieldCheck,
  },
  medio: {
    label: "Riesgo medio",
    shortLabel: "Medio",
    classes: "bg-[#FEF7E8] text-[#8E5300] border-[#F2DBAE]",
    Icon: AlertTriangle,
  },
  alto: {
    label: "Riesgo alto",
    shortLabel: "Alto",
    classes: "bg-[#FDF2F0] text-[#B33928] border-[#F2CFC9]",
    Icon: ShieldAlert,
  },
};

export function RiskBadge({ level, compact = false, className = "" }: RiskBadgeProps) {
  const { label, shortLabel, classes, Icon } = RISK_CONFIG[level];
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 text-xs font-semibold whitespace-nowrap ${classes} ${className}`}
    >
      <Icon className="size-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
      <span>{compact ? shortLabel : label}</span>
    </span>
  );
}
