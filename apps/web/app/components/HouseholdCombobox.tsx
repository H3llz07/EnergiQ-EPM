import { useEffect, useId, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from "react";
import { Check, ChevronDown, Search } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { apiClient, type HouseholdSummaryItem } from "~/lib/api/client";
import { formatDec1 } from "~/lib/format";
import { SPRING_SNAPPY } from "~/lib/motion";

interface HouseholdComboboxProps {
  currentId: string;
  onSelect: (householdId: string) => void;
}

export function HouseholdCombobox({ currentId, onSelect }: HouseholdComboboxProps) {
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [options, setOptions] = useState<HouseholdSummaryItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [fetchError, setFetchError] = useState<string | null>(null);
  const [activeIndex, setActiveIndex] = useState(0);
  const containerRef = useRef<HTMLDivElement>(null);
  const triggerRef = useRef<HTMLButtonElement>(null);
  const listId = useId();
  const inputId = useId();

  useEffect(() => {
    const handleOutside = (event: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };
    document.addEventListener("mousedown", handleOutside);
    return () => {
      document.removeEventListener("mousedown", handleOutside);
    };
  }, []);

  useEffect(() => {
    if (!open) return;
    const handleDocumentKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault();
        event.stopPropagation();
        setOpen(false);
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("keydown", handleDocumentKeyDown);
    return () => {
      document.removeEventListener("keydown", handleDocumentKeyDown);
    };
  }, [open]);

  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const timer = window.setTimeout(() => {
      setLoading(true);
      setFetchError(null);
      apiClient
        .getPortfolioHouseholds(
          { search: query.trim() || undefined, page: 1, page_size: 20 },
          controller.signal,
        )
        .then((res) => {
          setOptions(res.items);
          setActiveIndex(0);
        })
        .catch((err: unknown) => {
          if (controller.signal.aborted) return;
          setOptions([]);
          setFetchError(err instanceof Error ? err.message : "No fue posible buscar hogares.");
        })
        .finally(() => {
          if (!controller.signal.aborted) setLoading(false);
        });
    }, 150);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
  }, [open, query]);

  const selectHousehold = (householdId: string) => {
    setOpen(false);
    setQuery("");
    onSelect(householdId);
    triggerRef.current?.focus();
  };

  const handleKeyDown = (event: ReactKeyboardEvent<HTMLDivElement>) => {
    if (event.key === "Escape") {
      event.preventDefault();
      setOpen(false);
      triggerRef.current?.focus();
      return;
    }
    if (options.length === 0) return;

    if (event.key === "ArrowDown") {
      event.preventDefault();
      setActiveIndex((prev) => (prev + 1) % options.length);
    } else if (event.key === "ArrowUp") {
      event.preventDefault();
      setActiveIndex((prev) => (prev - 1 + options.length) % options.length);
    } else if (event.key === "Enter") {
      const target = options[activeIndex];
      if (target) {
        event.preventDefault();
        selectHousehold(target.household_id);
      }
    }
  };

  const activeOptionId = options[activeIndex]
    ? `${listId}-opt-${options[activeIndex].household_id}`
    : undefined;

  useEffect(() => {
    if (!open || !activeOptionId) return;
    document.getElementById(activeOptionId)?.scrollIntoView?.({ block: "nearest" });
  }, [open, activeOptionId]);

  return (
    <div ref={containerRef} className="relative">
      <button
        ref={triggerRef}
        type="button"
        aria-haspopup="listbox"
        aria-expanded={open}
        aria-controls={listId}
        onClick={() => setOpen((prev) => !prev)}
        className="inline-flex items-center justify-between gap-2 min-w-[210px] px-3.5 py-2 rounded-xl border border-border-epm bg-surface text-xs font-semibold text-ink hover:border-epm-mid transition-colors tabular-nums"
      >
        <span>Hogar: {currentId}</span>
        <m.span
          animate={{ rotate: open ? 180 : 0 }}
          transition={SPRING_SNAPPY}
          className="inline-flex shrink-0"
          aria-hidden="true"
        >
          <ChevronDown className="size-3.5 text-ink-muted" />
        </m.span>
      </button>

      <AnimatePresence>
        {open && (
          <m.div
            initial={{ opacity: 0, y: -4, scale: 0.98 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: -4, scale: 0.98 }}
            transition={SPRING_SNAPPY}
            onKeyDown={handleKeyDown}
            data-lenis-prevent=""
            data-lenis-prevent-wheel=""
            data-lenis-prevent-touch=""
            className="absolute start-0 top-full mt-1.5 w-80 max-w-[90vw] rounded-2xl border border-border-epm bg-surface shadow-lg z-30 p-2.5 space-y-2 origin-top-left overscroll-contain"
          >
          <div className="relative">
            <Search
              className="size-3.5 text-ink-muted absolute start-3 top-1/2 -translate-y-1/2 pointer-events-none"
              aria-hidden="true"
            />
            <label htmlFor={inputId} className="sr-only">
              Buscar hogar por ID o segmento
            </label>
            <input
              id={inputId}
              type="search"
              role="combobox"
              aria-autocomplete="list"
              aria-expanded={open}
              aria-controls={listId}
              aria-activedescendant={activeOptionId}
              autoFocus
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Buscar por ID (ej. HH_0012) o segmento..."
              className="w-full ps-8 pe-3 py-1.5 rounded-lg border border-border-epm bg-canvas text-xs text-ink placeholder:text-ink-muted focus:outline-none focus:border-epm-primary"
            />
          </div>

          <ul
            id={listId}
            role="listbox"
            data-lenis-prevent=""
            data-lenis-prevent-wheel=""
            data-lenis-prevent-touch=""
            className="max-h-60 overflow-y-auto overscroll-contain divide-y divide-border-epm/60"
          >
            {loading && (
              <li role="none" className="px-3 py-2 text-xs text-ink-muted">
                Buscando hogares...
              </li>
            )}
            {!loading && fetchError && (
              <li role="alert" className="px-3 py-2 text-xs text-risk-high">
                {fetchError}
              </li>
            )}
            {!loading && !fetchError && options.length === 0 && (
              <li role="none" className="px-3 py-2 text-xs text-ink-muted">
                Sin coincidencias para "{query}".
              </li>
            )}
            {!loading &&
              !fetchError &&
              options.map((item, idx) => {
                const selected = item.household_id === currentId;
                const focused = idx === activeIndex;
                return (
                  <li key={item.household_id} role="none">
                    <button
                      id={`${listId}-opt-${item.household_id}`}
                      type="button"
                      role="option"
                      aria-selected={selected}
                      onMouseEnter={() => setActiveIndex(idx)}
                      onClick={() => selectHousehold(item.household_id)}
                      className={`w-full px-3 py-2 text-start flex items-center justify-between gap-2 rounded-lg text-xs transition-colors ${
                        selected
                          ? "bg-epm-tint/60 font-bold text-epm-deep"
                          : focused
                            ? "bg-subtle text-ink"
                            : "text-ink hover:bg-subtle"
                      }`}
                    >
                      <span className="min-w-0 truncate">
                        <span className="font-semibold tabular-nums">{item.household_id}</span> ·{" "}
                        <span className="text-ink-muted">{item.segment_label}</span>
                      </span>
                      <span className="inline-flex items-center gap-1.5 shrink-0 tabular-nums">
                        <span className="text-ink-muted">ICE {formatDec1(item.ice_score)}</span>
                        {selected && <Check className="size-3.5 text-epm-primary" aria-hidden="true" />}
                      </span>
                    </button>
                  </li>
                );
              })}
          </ul>
          </m.div>
        )}
      </AnimatePresence>
    </div>
  );
}
