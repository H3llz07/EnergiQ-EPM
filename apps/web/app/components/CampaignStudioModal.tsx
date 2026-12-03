import { useEffect, useId, useMemo, useRef, useState } from "react";
import {
  ArrowRight,
  BellRing,
  Check,
  Clock,
  Copy,
  Download,
  Loader2,
  X,
} from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { Link } from "react-router";
import { useLenisControl } from "~/components/MotionProviders";
import {
  apiClient,
  type CampaignQueryParams,
  type CampaignStudioResponse,
} from "~/lib/api/client";
import { formatCop, formatDec1, formatInt } from "~/lib/format";
import { SPRING_SHEET } from "~/lib/motion";

const FOCUSABLE_SELECTOR =
  'a[href], button:not([disabled]), textarea:not([disabled]), input:not([disabled]), select:not([disabled]), [tabindex]:not([tabindex="-1"])';

const PRIORITY_BADGES: Record<string, { label: string; className: string }> = {
  critica_creg: {
    label: "Crítica CREG >110%",
    className: "border-risk-medium-border bg-risk-medium-bg text-risk-medium",
  },
  alta_mora: {
    label: "Protección tarifaria",
    className: "border-risk-high-border bg-risk-high-bg text-risk-high",
  },
  optimizacion_24h: {
    label: "Optimización 24h",
    className: "border-[#CBE5D6] bg-epm-tint text-epm-deep",
  },
};

interface CampaignStudioModalProps {
  open: boolean;
  onClose: () => void;
  filters: CampaignQueryParams;
}

export function CampaignStudioModal({ open, onClose, filters }: CampaignStudioModalProps) {
  const [data, setData] = useState<CampaignStudioResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const panelRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const titleId = useId();
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    setLoading(true);
    setError(null);
    apiClient
      .getPortfolioCampaign(filters, controller.signal)
      .then((res) => {
        setData(res);
      })
      .catch((err: unknown) => {
        if (controller.signal.aborted) return;
        setError(err instanceof Error ? err.message : "No fue posible generar la campaña App EPM.");
      })
      .finally(() => {
        if (!controller.signal.aborted) setLoading(false);
      });
    return () => controller.abort();
  }, [open, filters]);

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

  const sendBins = data?.send_hour_distribution ?? [];
  const campaignItems = data?.items ?? [];

  const maxHourCount = useMemo(() => {
    if (sendBins.length === 0) return 1;
    return Math.max(...sendBins.map((b) => b.count), 1);
  }, [sendBins]);

  const handleCopyPush = async (householdId: string, title: string, body: string) => {
    try {
      await navigator.clipboard?.writeText(`${title}\n${body}`);
    } catch {
      // Clipboard may be unavailable in restricted contexts
    }
    setCopiedId(householdId);
  };

  return (
    <AnimatePresence>
      {open && (
        <m.div
          key="campaign-studio-overlay"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          onClick={(e) => {
            if (e.target === e.currentTarget) onClose();
          }}
          className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-[#14201A]/45 backdrop-blur-[2px] no-print"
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
            className="bg-surface border border-border-epm rounded-2xl w-full max-w-4xl max-h-[88dvh] overflow-y-auto overscroll-contain shadow-[var(--shadow-elevated)]"
          >
            <div className="sticky top-0 bg-surface border-b border-border-epm px-6 py-4 flex flex-wrap items-start justify-between gap-4 z-10">
              <div className="space-y-1">
                <div className="flex items-center gap-2">
                  <span className="size-8 rounded-xl bg-epm-tint border border-[#CBE5D6] text-epm-deep flex items-center justify-center shrink-0">
                    <BellRing className="size-4" aria-hidden="true" />
                  </span>
                  <h2 id={titleId} className="text-base sm:text-lg font-bold text-ink">
                    Estudio de Campaña y Notificaciones App EPM
                  </h2>
                </div>
                <p className="text-xs text-ink-muted">
                  Programación 100% local 1 hora antes del pico personal 24h de cada hogar, con
                  prioridad CREG 101 120 e inversión $0 primero.
                </p>
              </div>
              <div className="flex items-center gap-2">
                <a
                  href={apiClient.getCampaignCsvUrl(filters)}
                  download="campana_notificaciones_app.csv"
                  className="inline-flex items-center gap-1.5 rounded-full bg-epm-primary px-4 py-2 text-xs font-semibold text-white hover:bg-epm-deep transition-colors"
                >
                  <Download className="size-3.5" aria-hidden="true" />
                  <span>Descargar campaña (CSV)</span>
                </a>
                <button
                  ref={closeBtnRef}
                  type="button"
                  onClick={onClose}
                  aria-label="Cerrar estudio de campaña App EPM"
                  className="size-9 rounded-full border border-border-epm flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle transition-colors shrink-0"
                >
                  <X className="size-4" aria-hidden="true" />
                </button>
              </div>
            </div>

            <div className="p-6 space-y-5">
              {loading && (
                <div className="rounded-xl border border-border-epm bg-canvas p-8 flex items-center justify-center gap-2 text-xs font-semibold text-ink-muted">
                  <Loader2 className="size-4 animate-spin text-epm-primary" aria-hidden="true" />
                  <span>Construyendo campaña personalizada sobre la cohorte activa...</span>
                </div>
              )}

              {error && (
                <div
                  role="alert"
                  className="rounded-xl border border-risk-high-border bg-risk-high-bg p-4 text-xs text-risk-high"
                >
                  {error}
                </div>
              )}

              {!loading && !error && data && (
                <>
                  <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
                    <div className="rounded-xl border border-border-epm bg-canvas p-3.5">
                      <dt className="text-[11px] font-medium text-ink-muted">Hogares en campaña</dt>
                      <dd className="mt-1 text-xl font-bold text-ink">
                        {formatInt(data.total_households)}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-[#CBE5D6] bg-epm-tint/45 p-3.5">
                      <dt className="text-[11px] font-medium text-epm-deep">Plan inversión $0</dt>
                      <dd className="mt-1 text-xl font-bold text-epm-deep">
                        {formatInt(data.zero_cost_households)}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-risk-medium-border bg-risk-medium-bg/55 p-3.5">
                      <dt className="text-[11px] font-medium text-risk-medium">
                        Recargo CREG &gt;110%
                      </dt>
                      <dd className="mt-1 text-xl font-bold text-ink">
                        {formatInt(data.creg_surcharge_households)}
                      </dd>
                    </div>
                    <div className="rounded-xl border border-border-epm bg-canvas p-3.5">
                      <dt className="text-[11px] font-medium text-ink-muted">Ahorro potencial/mes</dt>
                      <dd className="mt-1 text-lg font-bold text-epm-primary">
                        {formatCop(data.total_expected_saving_cop_month)}
                      </dd>
                      <p className="text-[11px] text-ink-muted">
                        {formatDec1(data.total_expected_saving_kwh_month)} kWh/mes
                      </p>
                    </div>
                  </dl>

                  {sendBins.length > 0 && (
                    <section className="rounded-xl border border-border-epm bg-canvas/70 p-4 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h3 className="text-xs font-bold text-ink flex items-center gap-1.5">
                          <Clock className="size-3.5 text-epm-deep" aria-hidden="true" />
                          <span>Ventana óptima de envío (1h antes del pico personal 24h)</span>
                        </h3>
                        <span className="text-[11px] text-ink-muted">
                          Evita enviar alertas masivas a ciegas a las 18:00
                        </span>
                      </div>
                      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs tabular-nums">
                        {sendBins.map((bin) => (
                          <div
                            key={bin.hour}
                            className="rounded-lg border border-border-epm bg-surface px-3 py-2 space-y-1"
                          >
                            <div className="flex items-center justify-between gap-2">
                              <span className="font-bold text-ink">{bin.hour_label}</span>
                              <span className="font-semibold text-epm-primary">
                                {bin.count === 1 ? "1 hogar" : `${formatInt(bin.count)} hogares`}
                              </span>
                            </div>
                            <div className="h-1.5 w-full rounded-full bg-subtle overflow-hidden">
                              <div
                                className="h-full rounded-full bg-epm-primary"
                                style={{
                                  width: `${Math.max(8, Math.round((bin.count / maxHourCount) * 100))}%`,
                                }}
                              />
                            </div>
                          </div>
                        ))}
                      </div>
                    </section>
                  )}

                  {campaignItems.length === 0 ? (
                    <div className="rounded-xl border border-dashed border-border-epm bg-canvas p-6 text-center text-xs text-ink-muted">
                      No hay hogares con notificaciones activas bajo los filtros seleccionados.
                    </div>
                  ) : (
                    <div className="space-y-2.5">
                      <div className="flex items-center justify-between text-xs text-ink-muted">
                        <span className="font-semibold text-ink">
                          Mensajes listos para App EPM (ordenados por prioridad)
                        </span>
                        <span className="tabular-nums">
                          Mostrando {formatInt(Math.min(12, campaignItems.length))} de{" "}
                          {formatInt(campaignItems.length)}
                        </span>
                      </div>

                      <ul className="space-y-2.5">
                        {campaignItems.slice(0, 12).map((item) => {
                          const badge = PRIORITY_BADGES[item.priority_tier] ?? {
                            label: "Optimización 24h",
                            className: "border-[#CBE5D6] bg-epm-tint text-epm-deep",
                          };
                          const paybackText =
                            item.estimated_cost_cop <= 0
                              ? "Inversión $0 · Inmediato"
                              : item.payback_months !== null && item.payback_months !== undefined
                                ? `Payback ≈ ${item.payback_months} meses`
                                : "Inversión ref.";
                          return (
                            <li
                              key={item.household_id}
                              className="rounded-xl border border-border-epm bg-canvas/70 p-4 space-y-2"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <div className="flex flex-wrap items-center gap-2">
                                  <span className="text-sm font-bold text-ink tabular-nums">
                                    {item.household_id}
                                  </span>
                                  <span
                                    className={`inline-flex items-center rounded-full border px-2 py-0.5 text-[11px] font-semibold ${badge.className}`}
                                  >
                                    {badge.label}
                                  </span>
                                  <span className="inline-flex items-center rounded-full border border-border-epm bg-surface px-2 py-0.5 text-[11px] font-medium text-ink-muted tabular-nums">
                                    {item.send_window_label}
                                  </span>
                                  <span className="inline-flex items-center rounded-full border border-[#CBE5D6] bg-epm-tint/50 px-2 py-0.5 text-[11px] font-semibold text-epm-deep tabular-nums">
                                    {paybackText}
                                  </span>
                                </div>

                                <div className="flex items-center gap-2">
                                  <button
                                    type="button"
                                    onClick={() =>
                                      handleCopyPush(
                                        item.household_id,
                                        item.push_title,
                                        item.push_body,
                                      )
                                    }
                                    className="inline-flex items-center gap-1 rounded-full border border-border-epm bg-surface px-2.5 py-1 text-[11px] font-semibold text-ink hover:border-epm-primary hover:text-epm-primary transition-colors"
                                  >
                                    {copiedId === item.household_id ? (
                                      <>
                                        <Check className="size-3 text-epm-primary" aria-hidden="true" />
                                        <span>Copiado</span>
                                      </>
                                    ) : (
                                      <>
                                        <Copy className="size-3" aria-hidden="true" />
                                        <span>Copiar push</span>
                                      </>
                                    )}
                                  </button>
                                  <Link
                                    to={`/hogar/${encodeURIComponent(item.household_id)}`}
                                    onClick={onClose}
                                    className="inline-flex items-center gap-1 text-[11px] font-semibold text-epm-primary hover:underline"
                                  >
                                    <span>Ficha</span>
                                    <ArrowRight className="size-3" aria-hidden="true" />
                                  </Link>
                                </div>
                              </div>

                              <div className="rounded-lg border border-border-epm bg-surface p-3 space-y-1 text-xs">
                                <p className="font-bold text-epm-deep">{item.push_title}</p>
                                <p className="text-ink-muted leading-relaxed">{item.push_body}</p>
                              </div>
                            </li>
                          );
                        })}
                      </ul>
                    </div>
                  )}
                </>
              )}
            </div>
          </m.div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
