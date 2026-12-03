import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useId,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";
import { ArrowRight, BookOpen, CircleHelp, Search, X } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import {
  GLOSSARY_CONCEPTS,
  GLOSSARY_SECTIONS,
  getConceptById,
  getConceptsForSection,
  type GlossaryConceptId,
  type GlossarySectionId,
} from "~/lib/glossary";
import { SPRING_SHEET } from "~/lib/motion";
import { useLenisControl } from "./MotionProviders";

interface ConceptGlossaryContextValue {
  isOpen: boolean;
  activeSection: GlossarySectionId;
  highlightedConceptId: GlossaryConceptId | null;
  openSectionGlossary: (
    sectionId: GlossarySectionId,
    highlightConceptId?: GlossaryConceptId,
  ) => void;
  closeGlossary: () => void;
}

const NOOP_CONTEXT: ConceptGlossaryContextValue = {
  isOpen: false,
  activeSection: "epm_overview",
  highlightedConceptId: null,
  openSectionGlossary: () => {},
  closeGlossary: () => {},
};

const ConceptGlossaryContext = createContext<ConceptGlossaryContextValue | null>(null);

export function useConceptGlossary(): ConceptGlossaryContextValue {
  return useContext(ConceptGlossaryContext) ?? NOOP_CONTEXT;
}

export function ConceptGlossaryProvider({ children }: { children: ReactNode }) {
  const [isOpen, setIsOpen] = useState(false);
  const [activeSection, setActiveSection] = useState<GlossarySectionId>("epm_overview");
  const [highlightedConceptId, setHighlightedConceptId] =
    useState<GlossaryConceptId | null>(null);

  const openSectionGlossary = useCallback(
    (sectionId: GlossarySectionId, highlightConceptId?: GlossaryConceptId) => {
      setActiveSection(sectionId);
      setHighlightedConceptId(highlightConceptId ?? null);
      setIsOpen(true);
    },
    [],
  );

  const closeGlossary = useCallback(() => {
    setIsOpen(false);
  }, []);

  const value = useMemo<ConceptGlossaryContextValue>(
    () => ({
      isOpen,
      activeSection,
      highlightedConceptId,
      openSectionGlossary,
      closeGlossary,
    }),
    [isOpen, activeSection, highlightedConceptId, openSectionGlossary, closeGlossary],
  );

  return (
    <ConceptGlossaryContext.Provider value={value}>
      {children}
      <ConceptGlossaryDrawer />
    </ConceptGlossaryContext.Provider>
  );
}

interface SectionGlossaryTriggerProps {
  sectionId: GlossarySectionId;
  compact?: boolean;
  className?: string;
}

export function SectionGlossaryTrigger({
  sectionId,
  compact = false,
  className = "",
}: SectionGlossaryTriggerProps) {
  const { openSectionGlossary } = useConceptGlossary();
  const count = getConceptsForSection(sectionId).length;

  return (
    <button
      type="button"
      onClick={() => openSectionGlossary(sectionId)}
      className={`no-print inline-flex items-center gap-1.5 rounded-full border border-border-epm bg-surface px-3 py-1.5 text-xs font-semibold text-epm-deep shadow-2xs transition-colors hover:border-epm-primary/40 hover:bg-epm-tint/60 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-epm-primary ${className}`}
    >
      <BookOpen className="size-3.5 shrink-0 text-epm-primary" strokeWidth={2} aria-hidden="true" />
      <span>
        {compact
          ? `Diccionario (${count})`
          : `Diccionario de esta sección (${count})`}
      </span>
    </button>
  );
}

interface ConceptHintButtonProps {
  conceptId: GlossaryConceptId;
  sectionId: GlossarySectionId;
  align?: "start" | "end";
  className?: string;
}

export function ConceptHintButton({
  conceptId,
  sectionId,
  align = "start",
  className = "",
}: ConceptHintButtonProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLSpanElement>(null);
  const popoverId = useId();
  const { openSectionGlossary } = useConceptGlossary();
  const concept = getConceptById(conceptId);

  useEffect(() => {
    if (!open) return;
    const onPointerDown = (event: MouseEvent) => {
      if (!containerRef.current?.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.stopPropagation();
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", onPointerDown);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      document.removeEventListener("mousedown", onPointerDown);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [open]);

  if (!concept) return null;

  return (
    <span
      ref={containerRef}
      className={`no-print relative inline-flex items-center align-middle ${className}`}
    >
      <button
        type="button"
        aria-label={`Definición de ${concept.shortLabel}`}
        aria-expanded={open}
        aria-controls={open ? popoverId : undefined}
        onClick={(e) => {
          e.stopPropagation();
          setOpen((prev) => !prev);
        }}
        className={`no-print inline-flex size-5 items-center justify-center rounded-full border transition-colors focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-epm-primary ${
          open
            ? "border-epm-primary bg-epm-tint text-epm-deep"
            : "border-border-epm bg-subtle/80 text-ink-muted hover:border-epm-primary/40 hover:bg-epm-tint/60 hover:text-epm-deep"
        }`}
      >
        <CircleHelp className="size-3.5" strokeWidth={2} aria-hidden="true" />
      </button>

      {open && (
        <div
          id={popoverId}
          role="region"
          aria-label={concept.term}
          onClick={(e) => e.stopPropagation()}
          className={`no-print absolute top-full z-40 mt-2 w-72 sm:w-80 max-w-[calc(100vw-2rem)] rounded-xl border border-border-epm bg-surface p-3.5 text-left shadow-[var(--shadow-elevated)] ${
            align === "end" ? "right-0" : "left-0"
          }`}
        >
          <div className="flex items-start justify-between gap-2 border-b border-border-epm/80 pb-2">
            <div className="min-w-0">
              <p className="text-xs font-bold text-ink leading-snug">{concept.term}</p>
              <span className="mt-1 inline-block rounded-full bg-epm-tint px-2 py-0.5 text-[11px] font-semibold text-epm-deep">
                {concept.metricBadge}
              </span>
            </div>
            <button
              type="button"
              onClick={() => setOpen(false)}
              aria-label={`Cerrar definición de ${concept.shortLabel}`}
              className="inline-flex size-6 shrink-0 items-center justify-center rounded-full text-ink-muted hover:bg-subtle hover:text-ink"
            >
              <X className="size-3.5" aria-hidden="true" />
            </button>
          </div>

          <div className="mt-2.5 space-y-2 text-xs leading-relaxed">
            <div>
              <p className="font-semibold text-epm-deep">En simple</p>
              <p className="text-ink">{concept.summary}</p>
            </div>
            <div className="rounded-lg bg-canvas px-2.5 py-2 border border-border-epm/70">
              <p className="font-semibold text-ink-muted">Cómo leerlo / Regla EPM</p>
              <p className="text-ink-muted">{concept.rule}</p>
            </div>
          </div>

          <div className="mt-2.5 pt-2 border-t border-border-epm/70 flex justify-end">
            <button
              type="button"
              onClick={() => {
                setOpen(false);
                openSectionGlossary(sectionId, conceptId);
              }}
              className="inline-flex items-center gap-1 text-xs font-semibold text-epm-primary hover:text-epm-deep"
            >
              <span>Ver en diccionario de la sección</span>
              <ArrowRight className="size-3.5" aria-hidden="true" />
            </button>
          </div>
        </div>
      )}
    </span>
  );
}

function ConceptGlossaryDrawer() {
  const { isOpen, activeSection, highlightedConceptId, closeGlossary } = useConceptGlossary();
  const [scope, setScope] = useState<"section" | "all">("section");
  const [query, setQuery] = useState("");
  const drawerRef = useRef<HTMLDivElement>(null);
  const closeBtnRef = useRef<HTMLButtonElement>(null);
  const previousFocusRef = useRef<HTMLElement | null>(null);
  const cardRefs = useRef<Record<string, HTMLElement | null>>({});
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  useEffect(() => {
    if (!isOpen) return;
    setScope("section");
    setQuery("");
  }, [isOpen, activeSection]);

  useEffect(() => {
    if (!isOpen) return;
    previousFocusRef.current = document.activeElement as HTMLElement | null;
    pauseLenis();

    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    const focusTarget =
      highlightedConceptId && cardRefs.current[highlightedConceptId]
        ? cardRefs.current[highlightedConceptId]
        : null;
    if (focusTarget && typeof focusTarget.scrollIntoView === "function") {
      focusTarget.scrollIntoView({ block: "nearest" });
    }
    window.requestAnimationFrame(() => {
      closeBtnRef.current?.focus();
    });

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        closeGlossary();
        return;
      }
      if (event.key === "Tab" && drawerRef.current) {
        const focusables = drawerRef.current.querySelectorAll<HTMLElement>(
          'button:not([disabled]), [href], input:not([disabled]), [tabindex]:not([tabindex="-1"])',
        );
        if (focusables.length === 0) return;
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last?.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first?.focus();
        }
      }
    };

    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
      resumeLenis();
      previousFocusRef.current?.focus();
    };
  }, [isOpen, highlightedConceptId, closeGlossary, pauseLenis, resumeLenis]);

  const sectionConcepts = useMemo(() => getConceptsForSection(activeSection), [activeSection]);

  const visibleConcepts = useMemo(() => {
    const base = scope === "section" ? sectionConcepts : GLOSSARY_CONCEPTS;
    const normalized = query.trim().toLowerCase();
    if (!normalized) return base;
    return base.filter((c) => {
      const haystack = `${c.term} ${c.shortLabel} ${c.metricBadge} ${c.summary} ${c.rule}`.toLowerCase();
      return haystack.includes(normalized);
    });
  }, [scope, sectionConcepts, query]);

  const sectionMeta = GLOSSARY_SECTIONS[activeSection];

  return (
    <AnimatePresence>
      {isOpen && (
        <m.div
          key="glossary-drawer-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.18 }}
          onClick={(e) => {
            if (e.target === e.currentTarget) closeGlossary();
          }}
          className="no-print fixed inset-0 z-50 flex justify-end bg-[#14201A]/40 backdrop-blur-[2px]"
        >
          <m.div
            ref={drawerRef}
            role="dialog"
            aria-modal="true"
            aria-label="Diccionario de conceptos"
            data-lenis-prevent=""
            data-lenis-prevent-wheel=""
            data-lenis-prevent-touch=""
            initial={{ x: "100%", opacity: 0.85 }}
            animate={{ x: 0, opacity: 1 }}
            exit={{ x: "100%", opacity: 0.85 }}
            transition={SPRING_SHEET}
            className="no-print flex h-full max-h-dvh w-full max-w-lg flex-col overflow-hidden border-l border-border-epm bg-surface shadow-[var(--shadow-elevated)]"
          >
            {/* Header */}
            <div className="shrink-0 flex items-start justify-between gap-3 border-b border-border-epm px-5 py-4">
              <div className="min-w-0">
                <div className="inline-flex items-center gap-1.5 text-xs font-semibold text-epm-primary">
                  <BookOpen className="size-3.5 shrink-0" aria-hidden="true" />
                  <span>Diccionario analítico EnergiQ</span>
                </div>
                <h2 className="mt-0.5 text-base font-bold text-ink truncate">
                  {sectionMeta.title}
                </h2>
              </div>
              <button
                ref={closeBtnRef}
                type="button"
                onClick={closeGlossary}
                aria-label="Cerrar diccionario de conceptos"
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-full border border-border-epm text-ink-muted hover:bg-subtle hover:text-ink"
              >
                <X className="size-4" aria-hidden="true" />
              </button>
            </div>

            {/* Search & Scope Filter */}
            <div className="shrink-0 space-y-3 border-b border-border-epm bg-canvas/70 px-5 py-3">
              <div role="search">
                <label htmlFor="epm-glossary-search" className="sr-only">
                  Buscar sigla o concepto
                </label>
                <div className="relative">
                  <Search
                    className="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-subtle"
                    aria-hidden="true"
                  />
                  <input
                    id="epm-glossary-search"
                    type="search"
                    value={query}
                    onChange={(e) => setQuery(e.target.value)}
                    placeholder="Buscar sigla o concepto (ej. ICE, Spearman, CREG)..."
                    className="w-full rounded-xl border border-border-epm bg-surface py-2 pl-9 pr-3 text-xs text-ink placeholder:text-ink-subtle focus:border-epm-primary focus:outline-none"
                  />
                </div>
              </div>

              <div className="flex items-center gap-2">
                <button
                  type="button"
                  onClick={() => setScope("section")}
                  aria-pressed={scope === "section"}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                    scope === "section"
                      ? "bg-epm-deep text-white"
                      : "border border-border-epm bg-surface text-ink-muted hover:text-ink"
                  }`}
                >
                  Esta sección ({sectionConcepts.length})
                </button>
                <button
                  type="button"
                  onClick={() => setScope("all")}
                  aria-pressed={scope === "all"}
                  className={`rounded-full px-3 py-1 text-xs font-semibold transition-colors ${
                    scope === "all"
                      ? "bg-epm-deep text-white"
                      : "border border-border-epm bg-surface text-ink-muted hover:text-ink"
                  }`}
                >
                  Todo el diccionario ({GLOSSARY_CONCEPTS.length})
                </button>
              </div>
            </div>

            {/* Concept Cards */}
            <div
              data-testid="glossary-scroll-container"
              data-lenis-prevent=""
              data-lenis-prevent-wheel=""
              data-lenis-prevent-touch=""
              className="flex-1 min-h-0 overflow-y-auto px-5 py-4 space-y-3 overscroll-contain"
            >
              {visibleConcepts.length === 0 ? (
                <div className="rounded-xl border border-dashed border-border-epm bg-canvas p-5 text-center text-xs text-ink-muted">
                  No se encontraron conceptos para «{query}». Prueba limpiar el filtro o cambiar a «Todo el diccionario».
                </div>
              ) : (
                visibleConcepts.map((concept) => {
                  const isHighlighted = highlightedConceptId === concept.id;
                  return (
                    <article
                      key={concept.id}
                      ref={(el) => {
                        cardRefs.current[concept.id] = el;
                      }}
                      className={`rounded-xl border p-3.5 space-y-2.5 transition-colors ${
                        isHighlighted
                          ? "border-epm-primary bg-epm-tint/45 shadow-xs"
                          : "border-border-epm bg-surface"
                      }`}
                    >
                      <div className="flex flex-wrap items-start justify-between gap-2">
                        <h3 className="text-sm font-bold text-ink leading-snug">
                          {concept.term}
                        </h3>
                        <span className="shrink-0 rounded-full bg-subtle border border-border-epm px-2 py-0.5 text-[11px] font-semibold text-epm-deep">
                          {concept.metricBadge}
                        </span>
                      </div>

                      <div className="space-y-1.5 text-xs leading-relaxed">
                        <p className="text-ink">
                          <span className="font-semibold text-epm-deep">En simple: </span>
                          {concept.summary}
                        </p>
                        <div className="rounded-lg border border-border-epm/70 bg-canvas/80 px-2.5 py-2 text-ink-muted">
                          <span className="font-semibold text-ink">Cómo leerlo / Regla EPM: </span>
                          {concept.rule}
                        </div>
                      </div>
                    </article>
                  );
                })
              )}
            </div>
          </m.div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
