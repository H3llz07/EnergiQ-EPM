import { useEffect, useRef } from "react";
import { ArrowRight, CheckCircle2, ExternalLink, Layers, Shield, X } from "lucide-react";
import { Link } from "react-router";
import { APP_LINKS } from "~/config/links";
import { useAppState } from "~/context/AppStateContext";

interface TechnicalGuideModalProps {
  open: boolean;
  onClose: () => void;
}

const DEFAULT_ASSUMPTIONS = [
  "Tarifa de referencia residencial: $ 890 COP/kWh (mercado regulado EPM).",
  "Ventana punta del sistema: 18:00–20:59 (horas 18, 19 y 20 locales).",
  "ICE (0–100) relativo a pares e invariante al tamaño; separado del Riesgo Tarifario.",
  "Usos finales en 2 capas: Capa 1 AMI medida (100%) + Capa 2 orientativa en rangos.",
];

export function TechnicalGuideModal({ open, onClose }: TechnicalGuideModalProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const { dataStatus } = useAppState();
  const assumptions =
    dataStatus?.assumptions && dataStatus.assumptions.length > 0
      ? dataStatus.assumptions
      : DEFAULT_ASSUMPTIONS;

  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog) return;

    if (open) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [open]);

  // Progressive fallback for browsers without native dialog closedby="any" (e.g., Safari)
  useEffect(() => {
    const dialog = dialogRef.current;
    if (!dialog || "closedBy" in HTMLDialogElement.prototype) return;

    let pressedOutside = false;
    const isOutside = (e: PointerEvent) => {
      const rect = dialog.getBoundingClientRect();
      return (
        e.clientX < rect.left ||
        e.clientX > rect.right ||
        e.clientY < rect.top ||
        e.clientY > rect.bottom
      );
    };
    const onPointerDown = (e: PointerEvent) => {
      pressedOutside = isOutside(e);
    };
    const onPointerUp = (e: PointerEvent) => {
      if (pressedOutside && isOutside(e)) {
        dialog.close();
      }
      pressedOutside = false;
    };

    dialog.addEventListener("pointerdown", onPointerDown);
    dialog.addEventListener("pointerup", onPointerUp);
    return () => {
      dialog.removeEventListener("pointerdown", onPointerDown);
      dialog.removeEventListener("pointerup", onPointerUp);
    };
  }, []);

  return (
    <dialog
      ref={dialogRef}
      aria-labelledby="tech-guide-title"
      onClose={onClose}
      className="epm-modal"
      {...({ closedby: "any" } as Record<string, string>)}
    >
      <div className="bg-surface border border-border-epm rounded-2xl w-full max-h-[88dvh] overflow-y-auto shadow-[var(--shadow-elevated)] overscroll-contain">
        <div className="sticky top-0 bg-surface border-b border-border-epm px-6 py-4 flex items-start justify-between gap-4">
          <div>
            <h2 id="tech-guide-title" className="text-lg font-bold text-ink">
              Guía técnica y trazabilidad metodológica
            </h2>
            <p className="text-sm text-ink-muted mt-0.5">
              Arquitectura local reproducible para el Hackatón Innóvate Grupo EPM 2026
            </p>
          </div>
          <button
            type="button"
            autoFocus
            onClick={onClose}
            aria-label="Cerrar guía técnica"
            className="size-9 rounded-full border border-border-epm flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150 shrink-0"
          >
            <X className="size-4" strokeWidth={2} aria-hidden="true" />
          </button>
        </div>

        <div className="p-6 space-y-6">
          <section className="space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
              <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
              <h2>1. Índice de Comportamiento Energético (ICE 0–100)</h2>
            </div>
            <p className="text-sm text-ink-muted leading-relaxed">
              El ICE resume el patrón horario AMI de cada hogar en cuatro subíndices explicables:
              Forma de curva y punta (35%), Estabilidad diaria (25%), Carga base nocturna (25%) y
              Calidad eléctrica opcional (15%, renormalizable automáticamente). Su robustez se audita
              con correlación Spearman contra pesos iguales y entropía/varianza.
            </p>
          </section>

          <section className="space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
              <Shield className="size-4 shrink-0" aria-hidden="true" />
              <h2>2. Separación estricta del Riesgo Tarifario</h2>
            </div>
            <p className="text-sm text-ink-muted leading-relaxed">
              La vulnerabilidad económica ante alzas tarifarias se modela como un eje independiente
              del ICE. Nunca penaliza el puntaje eléctrico del hogar; activa acompañamiento
              preventivo y priorización social ante escenarios de El Niño.
            </p>
          </section>

          <section className="space-y-2.5">
            <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
              <Layers className="size-4 shrink-0" aria-hidden="true" />
              <h2>3. Usos finales en dos capas verificables</h2>
            </div>
            <p className="text-sm text-ink-muted leading-relaxed">
              <strong>Capa 1 (AMI 100%):</strong> desagregación exacta medida por el medidor (carga
              base nocturna, bloque diurno, pico vespertino-nocturno y componente reactiva/picos).{" "}
              <strong>Capa 2 (Rangos sin submedición):</strong> bandas porcentuales orientativas
              para evitar falsa precisión sin medición por circuito.
            </p>
          </section>

          <section className="rounded-xl bg-canvas border border-border-epm p-4 space-y-2.5">
            <h2 className="text-xs font-semibold text-ink-muted">
              Supuestos metodológicos activos
            </h2>
            <ul className="space-y-1.5 text-xs text-ink">
              {assumptions.map((item) => (
                <li
                  key={item}
                  className="bg-surface border border-border-epm rounded-lg px-3 py-2 text-ink-muted"
                >
                  {item}
                </li>
              ))}
            </ul>
          </section>
        </div>

        <div className="border-t border-border-epm px-6 py-4 bg-canvas/60 flex flex-wrap items-center justify-between gap-3">
          <a
            href={APP_LINKS.localTechnicalGuide}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 text-xs font-semibold text-epm-primary hover:text-epm-deep underline underline-offset-2"
          >
            <span>Abrir resumen técnico HTML local</span>
            <ExternalLink className="size-3.5" aria-hidden="true" />
          </a>

          <div className="flex flex-wrap items-center gap-2.5">
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-full border border-border-epm bg-surface text-sm font-medium text-ink hover:bg-subtle transition-colors duration-150"
            >
              Cerrar
            </button>
            <Link
              to="/epm/auditoria"
              onClick={onClose}
              className="inline-flex items-center gap-2 ps-5 pe-4 py-2 rounded-full bg-epm-primary text-white text-sm font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.96]"
            >
              <span>Abrir Auditoría Metodológica</span>
              <ArrowRight className="size-4" strokeWidth={2} aria-hidden="true" />
            </Link>
          </div>
        </div>
      </div>
    </dialog>
  );
}
