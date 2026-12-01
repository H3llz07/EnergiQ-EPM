import { Database } from "lucide-react";
import { Link } from "react-router";
import { useAppState } from "~/context/AppStateContext";

export function DemoBanner() {
  const { datasetMode } = useAppState();

  if (datasetMode !== "synthetic_demo") {
    return null;
  }

  return (
    <div
      role="status"
      aria-live="polite"
      className="no-print w-full bg-[#EAF2EE] border-b border-border-epm text-ink px-4 py-1.5"
    >
      <div className="max-w-[1440px] mx-auto flex flex-wrap items-center justify-between gap-x-4 gap-y-1 text-xs">
        <div className="flex items-center gap-2 min-w-0">
          <Database
            className="size-3.5 text-epm-deep shrink-0"
            strokeWidth={1.9}
            aria-hidden="true"
          />
          <p className="text-ink font-medium truncate sm:whitespace-normal">
            Modo demostración con datos sintéticos — listo para conectar al dataset real de EPM
          </p>
        </div>
        <Link
          to="/epm/auditoria"
          className="text-epm-primary hover:text-epm-deep font-semibold underline underline-offset-2 shrink-0 transition-colors duration-150"
        >
          Ver supuestos y trazabilidad
        </Link>
      </div>
    </div>
  );
}
