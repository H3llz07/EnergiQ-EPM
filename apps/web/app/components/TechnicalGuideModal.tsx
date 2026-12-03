import { useEffect, useRef } from "react";
import { ArrowRight, CheckCircle2, ExternalLink, Layers, Shield, ShieldCheck, X } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { Link } from "react-router";
import { APP_LINKS } from "~/config/links";
import { useAppState } from "~/context/AppStateContext";
import { SPRING_SHEET } from "~/lib/motion";
import { useLenisControl } from "./MotionProviders";

interface TechnicalGuideModalProps {
  open: boolean;
  onClose: () => void;
}

const DEFAULT_ASSUMPTIONS = [
  "Tarifa de referencia residencial: $ 770 COP/kWh (mercado regulado EPM).",
  "Ventana punta del sistema: 18:00–21:59 (horas 18, 19, 20 y 21 locales).",
  "ICE (0–100) relativo a pares e invariante al tamaño; separado del Riesgo Tarifario.",
  "Usos finales en 2 capas: Capa 1 AMI medida (100%) + Capa 2 orientativa en rangos.",
];

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

export function TechnicalGuideModal({ open, onClose }: TechnicalGuideModalProps) {
  const panelRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const { dataStatus } = useAppState();
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  const assumptions =
    dataStatus?.assumptions && dataStatus.assumptions.length > 0
      ? dataStatus.assumptions
      : DEFAULT_ASSUMPTIONS;

  useEffect(() => {
    if (!open) return;

    previousFocusRef.current =
      document.activeElement instanceof HTMLElement ? document.activeElement : null;
    pauseLenis();

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const rafFocus = window.requestAnimationFrame(() => {
      closeBtnRef.current?.focus();
    });

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        onClose();
        return;
      }

      if (event.key === "Tab" && panelRef.current) {
        const focusables = Array.from(
          panelRef.current.querySelectorAll<HTMLElement>(FOCUSABLE_SELECTOR),
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (!first || !last) return;

        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.cancelAnimationFrame(rafFocus);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
      resumeLenis();
      previousFocusRef.current?.focus();
    };
  }, [open, onClose, pauseLenis, resumeLenis]);

  return (
    <AnimatePresence>
      {open && (
        <m.div
          key="tech-guide-overlay"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          onClick={(e) => {
            if (e.target === e.currentTarget) onClose();
          }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#14201A]/40 backdrop-blur-[2px] no-print"
        >
          <m.div
            ref={panelRef}
            role="dialog"
            aria-modal="true"
            aria-labelledby="tech-guide-title"
            data-lenis-prevent=""
            data-lenis-prevent-wheel=""
            data-lenis-prevent-touch=""
            initial={{ opacity: 0, y: 14, scale: 0.97 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.98 }}
            transition={SPRING_SHEET}
            className="bg-surface border border-border-epm rounded-2xl w-full max-w-2xl max-h-[88dvh] overflow-y-auto shadow-[var(--shadow-elevated)] overscroll-contain"
          >
            <div className="sticky top-0 bg-surface border-b border-border-epm px-6 py-4 flex items-start justify-between gap-4 z-10">
              <div>
                <h2 id="tech-guide-title" className="text-lg font-bold text-ink">
                  Guía técnica y trazabilidad metodológica
                </h2>
                <p className="text-sm text-ink-muted mt-0.5">
                  Arquitectura local reproducible para el Hackatón Innóvate Grupo EPM 2026
                </p>
              </div>
              <button
                ref={closeBtnRef}
                type="button"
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
                  Calidad eléctrica opcional (15%, renormalizable automáticamente). Su robustez se
                  audita con correlación Spearman contra pesos iguales y entropía/varianza.
                </p>
              </section>

              <section className="space-y-2.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
                  <Shield className="size-4 shrink-0" aria-hidden="true" />
                  <h2>2. Separación estricta del Riesgo Tarifario</h2>
                </div>
                <p className="text-sm text-ink-muted leading-relaxed">
                  La vulnerabilidad económica ante alzas tarifarias se modela como un eje
                  independiente del ICE. Nunca penaliza el puntaje eléctrico del hogar; activa
                  acompañamiento preventivo y priorización social ante escenarios de El Niño.
                </p>
              </section>

              <section className="space-y-2.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
                  <Layers className="size-4 shrink-0" aria-hidden="true" />
                  <h2>3. Usos finales en dos capas verificables</h2>
                </div>
                <p className="text-sm text-ink-muted leading-relaxed">
                  <strong>Capa 1 (AMI 100%):</strong> desagregación exacta medida por el medidor
                  (carga base nocturna, bloque diurno, pico vespertino-nocturno y componente
                  reactiva/picos). <strong>Capa 2 (Rangos sin submedición):</strong> bandas
                  porcentuales orientativas para evitar falsa precisión sin medición por circuito.
                </p>
              </section>

              <section className="space-y-2.5">
                <div className="flex items-center gap-2 text-sm font-semibold text-epm-deep">
                  <ShieldCheck className="size-4 shrink-0" aria-hidden="true" />
                  <h2>4. Privacidad de datos y espectro horario 24h</h2>
                </div>
                <p className="text-sm text-ink-muted leading-relaxed">
                  Por protección de datos (Sec. 13), variables como{" "}
                  <strong>estrato, ubicación, tipo de vivienda y notificaciones</strong> no están
                  disponibles en el dataset real EPM; el ICE evalúa pares sobre cohorte global. En
                  lugar de mirar solo 18:00–21:59, el sistema perfila el{" "}
                  <strong>espectro horario 24h completo</strong> (ventana móvil personal de 3h y
                  regímenes horarios) junto a la punta oficial del SIN.
                </p>
              </section>

              <section className="space-y-2">
                <h2 className="text-xs font-semibold text-ink-muted">
                  5. Fuentes regulatorias y sectoriales citadas (2022–2026)
                </h2>
                <ul className="space-y-1 text-xs text-ink-muted">
                  {(dataStatus?.external_references ?? []).length > 0 ? (
                    (dataStatus?.external_references ?? []).map((ref) => (
                      <li key={`${ref.entity}-${ref.document}`}>
                        <strong className="text-ink">{ref.entity}:</strong> {ref.document} (
                        {ref.year}) — {ref.justification}
                      </li>
                    ))
                  ) : (
                    <>
                      <li>
                        <strong className="text-ink">CREG:</strong> Resolución CREG 101 120 de
                        2026 (meta individual y bandas &lt;90%, 90–110%, &gt;110%).
                      </li>
                      <li>
                        <strong className="text-ink">XM / EPM / IPMVP:</strong> Punta SIN
                        18:00–21:59, tarifa CU 2026 y protocolo de verificación Opción C.
                      </li>
                    </>
                  )}
                </ul>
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
          </m.div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
