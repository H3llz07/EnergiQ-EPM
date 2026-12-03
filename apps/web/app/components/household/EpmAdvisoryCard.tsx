import { useEffect, useId, useMemo, useRef, useState, type FormEvent } from "react";
import { createPortal } from "react-dom";
import {
  BellRing,
  Check,
  CheckCircle2,
  Copy,
  ExternalLink,
  Headset,
  PhoneCall,
  X,
} from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { useLenisControl } from "~/components/MotionProviders";
import { APP_LINKS } from "~/config/links";
import type {
  HouseholdDetailResponse,
  HouseholdSimulationResponse,
} from "~/lib/api/client";
import { buildAppPushPreview } from "~/lib/appNotification";
import { formatCop, formatDec1, formatDec2 } from "~/lib/format";
import { SPRING_SHEET } from "~/lib/motion";

interface EpmAdvisoryCardProps {
  household: HouseholdDetailResponse;
  selectedOfferIds: string[];
  simResult: HouseholdSimulationResponse | null;
}

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

const CONTACT_CHANNELS = [
  { id: "llamada", label: "Llamada telefónica" },
  { id: "whatsapp", label: "WhatsApp oficial EPM" },
  { id: "oficina", label: "Oficina de atención presencial" },
] as const;

const TIME_SLOTS = [
  "Mañana (8:00–12:00)",
  "Tarde (14:00–17:30)",
  "Cualquier horario hábil",
] as const;

export function EpmAdvisoryCard({
  household,
  selectedOfferIds,
  simResult,
}: EpmAdvisoryCardProps) {
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState(false);
  const [pushCopied, setPushCopied] = useState(false);
  const [channel, setChannel] = useState<string>("llamada");
  const [timeSlot, setTimeSlot] = useState<string>(TIME_SLOTS[0]);
  const [contactNote, setContactNote] = useState("");
  const [submittedRef, setSubmittedRef] = useState<string | null>(null);

  const panelRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const titleId = useId();
  const channelId = useId();
  const slotId = useId();
  const noteId = useId();
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  const selectedOffers = useMemo(
    () => household.recommendations.filter((rec) => selectedOfferIds.includes(rec.offer_id)),
    [household.recommendations, selectedOfferIds],
  );

  const pushPreview = useMemo(
    () => buildAppPushPreview(household, selectedOffers, simResult),
    [household, selectedOffers, simResult],
  );

  const handleCopyPush = async () => {
    try {
      await navigator.clipboard?.writeText(`${pushPreview.title}\n${pushPreview.body}`);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
    setPushCopied(true);
  };

  const summaryText = useMemo(() => {
    const actionsList =
      selectedOffers.length > 0
        ? selectedOffers
            .map(
              (o) =>
                `- ${o.title} (${formatDec1(o.saving_kwh_month)} kWh/mes · ${formatCop(o.saving_cop_month)}/mes)`,
            )
            .join("\n")
        : "- Sin acciones marcadas todavía (solicita orientación general de ahorro)";

    const savingCop = simResult ? formatCop(simResult.saving_cop_month) : "Por calcular";
    const savingKwh = simResult ? `${formatDec1(simResult.saving_kwh_month)} kWh/mes` : "Por calcular";
    const peakKw = simResult ? `${formatDec2(simResult.peak_reduction_kw)} kW` : "Por calcular";

    return [
      `Solicitud de asesoría EPM — Plan de alivio EnergiQ`,
      `Hogar: ${household.household_id} (${household.segment_label})`,
      `Consumo actual: ${formatDec1(household.monthly_kwh)} kWh/mes`,
      `Ahorro mensual estimado: ${savingCop} (${savingKwh})`,
      `Alivio en punta SIN: ${peakKw}`,
      `Acciones seleccionadas:`,
      actionsList,
    ].join("\n");
  }, [household, selectedOffers, simResult]);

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
        setOpen(false);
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
  }, [open, pauseLenis, resumeLenis]);

  const handleOpenModal = () => {
    setCopied(false);
    setSubmittedRef(null);
    setOpen(true);
  };

  const handleCopySummary = async () => {
    try {
      await navigator.clipboard?.writeText(summaryText);
    } catch {
      // Clipboard may be unavailable in restricted contexts; feedback still confirms preparation
    }
    setCopied(true);
  };

  const handleSubmitLocal = (event: FormEvent) => {
    event.preventDefault();
    const channelCode = channel.slice(0, 3).toUpperCase();
    setSubmittedRef(
      `EPM-LOC-${household.household_id}-${selectedOffers.length}ACC-${channelCode}`,
    );
  };

  return (
    <>
      <section
        aria-label="Asesoría con EPM sobre el plan de alivio"
        className="rounded-2xl border border-[#CBE5D6] bg-epm-tint/45 p-5 print:p-3 space-y-3.5 print:space-y-1.5 shadow-[var(--shadow-card)] print-break-avoid"
      >
        <div className="flex items-start gap-3">
          <div className="size-9 rounded-xl bg-epm-deep text-white flex items-center justify-center shrink-0">
            <Headset className="size-4.5" aria-hidden="true" />
          </div>
          <div className="space-y-1 min-w-0">
            <h2 className="text-sm sm:text-base font-bold text-ink">
              Asesoría EPM para tu plan de alivio
            </h2>
            <p className="text-xs text-ink-muted leading-relaxed">
              ¿Quieres revisar cómo implementar{" "}
              {selectedOffers.length === 1
                ? "la acción elegida"
                : `las ${selectedOffers.length} acciones elegidas`}
              {simResult
                ? ` (${formatCop(simResult.saving_cop_month)}/mes estimados)`
                : ""}{" "}
              con un asesor de EPM?
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleOpenModal}
          className="no-print w-full inline-flex items-center justify-center gap-2 rounded-full bg-epm-primary px-4 py-2.5 text-xs font-semibold text-white hover:bg-epm-deep transition-[transform,background-color] duration-150 ease-out active:scale-[0.98]"
        >
          <PhoneCall className="size-3.5" aria-hidden="true" />
          <span>Solicitar asesoría con EPM</span>
        </button>

        <div className="print-only rounded-xl border border-[#CBE5D6] bg-surface px-3.5 py-2.5 print:px-3 print:py-2 text-xs text-ink">
          <p className="font-semibold text-epm-deep">Canales oficiales de atención EPM</p>
          <p className="text-ink-muted mt-0.5 tabular-nums">
            Línea de atención: <strong className="text-ink">604 44 44 115</strong> · Portal
            Clientes:{" "}
            <strong className="text-ink">www.epm.com.co/clientesyusuarios/energia/</strong>
          </p>
        </div>

        <p className="text-[11px] text-ink-muted text-center">
          Gestión 100% local (sin envíos automáticos a APIs externas).
        </p>

        <div
          aria-label="Vista previa de notificación App EPM"
          className="no-print rounded-xl border border-border-epm bg-surface p-3.5 space-y-2"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="inline-flex items-center gap-1.5 text-[11px] font-bold text-epm-deep">
              <BellRing className="size-3.5 shrink-0" aria-hidden="true" />
              <span>Vista previa: Notificación App EPM (local)</span>
            </span>
            <span className="rounded-full bg-epm-tint border border-[#CBE5D6] px-2 py-0.5 text-[10px] font-semibold text-epm-deep">
              {pushPreview.categoryLabel}
            </span>
          </div>
          <div className="space-y-1 text-xs">
            <p className="font-bold text-ink">{pushPreview.title}</p>
            <p className="text-ink-muted leading-relaxed">{pushPreview.body}</p>
          </div>
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1.5 border-t border-border-epm/80 text-[11px]">
            <span className="text-ink-muted tabular-nums">{pushPreview.sendWindowLabel}</span>
            <button
              type="button"
              onClick={handleCopyPush}
              className="inline-flex items-center gap-1 rounded-full border border-border-epm bg-canvas px-2.5 py-1 font-semibold text-ink hover:border-epm-primary hover:text-epm-primary transition-colors"
            >
              {pushCopied ? (
                <>
                  <Check className="size-3 text-epm-primary" aria-hidden="true" />
                  <span>Notificación copiada</span>
                </>
              ) : (
                <>
                  <Copy className="size-3" aria-hidden="true" />
                  <span>Copiar notificación</span>
                </>
              )}
            </button>
          </div>
        </div>
      </section>

      {typeof document !== "undefined" &&
        createPortal(
          <AnimatePresence>
            {open && (
              <m.div
                key="epm-advisory-overlay"
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                onClick={(e) => {
                  if (e.target === e.currentTarget) setOpen(false);
                }}
                className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#14201A]/40 backdrop-blur-[2px] no-print"
              >
            <m.div
              ref={panelRef}
              role="dialog"
              aria-modal="true"
              aria-labelledby={titleId}
              data-lenis-prevent=""
              data-lenis-prevent-wheel=""
              data-lenis-prevent-touch=""
              initial={{ opacity: 0, y: 14, scale: 0.97 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={{ opacity: 0, y: 10, scale: 0.98 }}
              transition={SPRING_SHEET}
              className="bg-surface border border-border-epm rounded-2xl w-full max-w-xl max-h-[88dvh] overflow-y-auto overscroll-contain shadow-[var(--shadow-elevated)]"
            >
              <div className="sticky top-0 bg-surface border-b border-border-epm px-6 py-4 flex items-start justify-between gap-4 z-10">
                <div>
                  <h2 id={titleId} className="text-base sm:text-lg font-bold text-ink">
                    Asesoría personalizada EPM — Hogar {household.household_id}
                  </h2>
                  <p className="text-xs text-ink-muted mt-0.5">
                    Resumen prellenado 100% local para compartir con un asesor oficial de EPM.
                  </p>
                </div>
                <button
                  ref={closeBtnRef}
                  type="button"
                  onClick={() => setOpen(false)}
                  aria-label="Cerrar asesoría EPM"
                  className="size-9 rounded-full border border-border-epm flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle transition-colors shrink-0"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              </div>

              <div className="p-6 space-y-5 text-xs">
                <div className="rounded-xl border border-border-epm bg-canvas p-4 space-y-2.5">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-bold text-ink">Resumen del plan seleccionado</span>
                    {simResult && (
                      <span className="rounded-full bg-epm-tint border border-[#CBE5D6] px-2.5 py-0.5 font-semibold text-epm-deep tabular-nums">
                        {formatCop(simResult.saving_cop_month)}/mes ·{" "}
                        {formatDec1(simResult.saving_kwh_month)} kWh
                      </span>
                    )}
                  </div>
                  {selectedOffers.length > 0 ? (
                    <ul className="space-y-1 text-ink-muted">
                      {selectedOffers.map((offer) => (
                        <li key={offer.offer_id} className="flex items-center justify-between gap-2">
                          <span className="font-medium text-ink">• {offer.title}</span>
                          <span className="tabular-nums shrink-0">
                            {formatCop(offer.saving_cop_month)}/mes
                          </span>
                        </li>
                      ))}
                    </ul>
                  ) : (
                    <p className="text-ink-muted">
                      No hay acciones activadas en el simulador. Puedes solicitar orientación general
                      para tu perfil ({household.segment_label}).
                    </p>
                  )}

                  <div className="pt-2 border-t border-border-epm flex flex-wrap items-center justify-between gap-2">
                    <button
                      type="button"
                      onClick={handleCopySummary}
                      className="inline-flex items-center gap-1.5 rounded-full border border-border-epm bg-surface px-3.5 py-1.5 font-semibold text-ink hover:border-epm-primary hover:text-epm-primary transition-colors"
                    >
                      {copied ? (
                        <>
                          <Check className="size-3.5 text-epm-primary" aria-hidden="true" />
                          <span>Resumen copiado</span>
                        </>
                      ) : (
                        <>
                          <Copy className="size-3.5" aria-hidden="true" />
                          <span>Copiar resumen del plan</span>
                        </>
                      )}
                    </button>
                    <span className="text-[11px] text-ink-muted">
                      Línea EPM: <strong className="text-ink tabular-nums">604 44 44 115</strong>
                    </span>
                  </div>
                </div>

                {submittedRef ? (
                  <div
                    role="status"
                    className="rounded-xl border border-[#CBE5D6] bg-epm-tint/60 p-4 space-y-2"
                  >
                    <div className="flex items-center gap-2 text-sm font-bold text-epm-deep">
                      <CheckCircle2 className="size-4 shrink-0" aria-hidden="true" />
                      <span>Solicitud preparada en modo local</span>
                    </div>
                    <p className="text-ink">
                      Código de referencia local:{" "}
                      <strong className="tabular-nums">{submittedRef}</strong>
                    </p>
                    <p className="text-ink-muted leading-relaxed">
                      Por privacidad, EnergiQ no envía datos automáticamente a servidores externos.
                      Copia el resumen superior y comunícate por los canales oficiales de EPM.
                    </p>
                    <a
                      href={APP_LINKS.epmEnergia}
                      target="_blank"
                      rel="noreferrer"
                      className="inline-flex items-center gap-1.5 font-semibold text-epm-primary hover:text-epm-deep underline underline-offset-2"
                    >
                      <span>Ir a canales oficiales de Energía EPM</span>
                      <ExternalLink className="size-3.5" aria-hidden="true" />
                    </a>
                  </div>
                ) : (
                  <form onSubmit={handleSubmitLocal} className="space-y-3.5">
                    <div className="grid sm:grid-cols-2 gap-3">
                      <div className="space-y-1">
                        <label htmlFor={channelId} className="block font-semibold text-ink-muted">
                          Canal preferido
                        </label>
                        <select
                          id={channelId}
                          value={channel}
                          onChange={(e) => setChannel(e.target.value)}
                          className="w-full rounded-xl border border-border-epm bg-canvas px-3 py-2 text-xs text-ink"
                        >
                          {CONTACT_CHANNELS.map((item) => (
                            <option key={item.id} value={item.id}>
                              {item.label}
                            </option>
                          ))}
                        </select>
                      </div>

                      <div className="space-y-1">
                        <label htmlFor={slotId} className="block font-semibold text-ink-muted">
                          Franja horaria
                        </label>
                        <select
                          id={slotId}
                          value={timeSlot}
                          onChange={(e) => setTimeSlot(e.target.value)}
                          className="w-full rounded-xl border border-border-epm bg-canvas px-3 py-2 text-xs text-ink"
                        >
                          {TIME_SLOTS.map((slot) => (
                            <option key={slot} value={slot}>
                              {slot}
                            </option>
                          ))}
                        </select>
                      </div>
                    </div>

                    <div className="space-y-1">
                      <label htmlFor={noteId} className="block font-semibold text-ink-muted">
                        Comentario o duda para el asesor (opcional)
                      </label>
                      <textarea
                        id={noteId}
                        rows={2}
                        value={contactNote}
                        onChange={(e) => setContactNote(e.target.value)}
                        placeholder="Ej. Quiero confirmar requisitos para Solar + Baterías o Prepago..."
                        className="w-full rounded-xl border border-border-epm bg-canvas px-3 py-2 text-xs text-ink placeholder:text-ink-muted"
                      />
                    </div>

                    <div className="flex flex-wrap items-center justify-end gap-2 pt-2 border-t border-border-epm">
                      <button
                        type="button"
                        onClick={() => setOpen(false)}
                        className="rounded-full border border-border-epm bg-surface px-4 py-2 font-semibold text-ink hover:bg-subtle transition-colors"
                      >
                        Cancelar
                      </button>
                      <button
                        type="submit"
                        className="rounded-full bg-epm-primary px-4 py-2 font-semibold text-white hover:bg-epm-deep transition-colors"
                      >
                        Registrar solicitud local
                      </button>
                    </div>
                  </form>
                )}
              </div>
            </m.div>
          </m.div>
            )}
          </AnimatePresence>,
          document.body,
        )}
    </>
  );
}
