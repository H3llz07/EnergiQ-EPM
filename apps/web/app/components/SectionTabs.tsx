import { useEffect, useId, useRef, type KeyboardEvent, type ReactNode } from "react";
import { m } from "motion/react";
import { SPRING_SNAPPY } from "~/lib/motion";

export interface SectionTabItem {
  id: string;
  label: string;
  badge?: string;
  printTitle?: string;
  content: ReactNode;
}

interface SectionTabsProps {
  ariaLabel: string;
  tabs: SectionTabItem[];
  activeTabId: string;
  onChange: (tabId: string) => void;
  headerRight?: ReactNode;
}

/**
 * Accessible horizontal single-row tabbed workspace.
 * Uses hidden="until-found" on inactive panels so Ctrl+F, tests, and @media print stay intact.
 */
export function SectionTabs({
  ariaLabel,
  tabs,
  activeTabId,
  onChange,
  headerRight,
}: SectionTabsProps) {
  const baseId = useId();
  const tabRefs = useRef<Array<HTMLButtonElement | null>>([]);
  const panelRefs = useRef<Array<HTMLDivElement | null>>([]);

  // Sync hidden="until-found" attribute (React 19 coerces string prop to boolean hidden="")
  // and listen to find-in-page (beforematch) on inactive panels.
  useEffect(() => {
    const cleanups: Array<() => void> = [];
    panelRefs.current.forEach((panel, index) => {
      if (!panel) return;
      const tab = tabs[index];
      if (!tab) return;
      if (tab.id === activeTabId) {
        panel.removeAttribute("hidden");
      } else {
        panel.setAttribute("hidden", "until-found");
      }
      const onBeforeMatch = () => {
        onChange(tab.id);
      };
      panel.addEventListener("beforematch", onBeforeMatch);
      cleanups.push(() => panel.removeEventListener("beforematch", onBeforeMatch));
    });
    return () => {
      cleanups.forEach((fn) => fn());
    };
  }, [tabs, activeTabId, onChange]);

  const handleKeyDown = (event: KeyboardEvent<HTMLButtonElement>, currentIndex: number) => {
    const count = tabs.length;
    if (count === 0) return;

    let nextIndex: number | null = null;
    if (event.key === "ArrowRight") {
      nextIndex = (currentIndex + 1) % count;
    } else if (event.key === "ArrowLeft") {
      nextIndex = (currentIndex - 1 + count) % count;
    } else if (event.key === "Home") {
      nextIndex = 0;
    } else if (event.key === "End") {
      nextIndex = count - 1;
    }

    if (nextIndex !== null) {
      event.preventDefault();
      const targetTab = tabs[nextIndex];
      if (targetTab) {
        onChange(targetTab.id);
        tabRefs.current[nextIndex]?.focus();
      }
    }
  };

  return (
    <div className="space-y-4">
      <div className="no-print border-b border-border-epm bg-surface rounded-2xl px-2 pt-1.5 shadow-[var(--shadow-card)] flex flex-wrap items-center justify-between gap-2">
        <div
          role="tablist"
          aria-label={ariaLabel}
          className="flex items-center gap-1 overflow-x-auto"
        >
          {tabs.map((tab, index) => {
            const isSelected = tab.id === activeTabId;
            const tabDomId = `${baseId}-tab-${tab.id}`;
            return (
              <button
                key={tab.id}
                ref={(el) => {
                  tabRefs.current[index] = el;
                }}
                id={tabDomId}
                type="button"
                role="tab"
                aria-selected={isSelected}
                tabIndex={isSelected ? 0 : -1}
                onClick={() => onChange(tab.id)}
                onKeyDown={(e) => handleKeyDown(e, index)}
                className={`epm-tab-btn relative shrink-0 inline-flex items-center gap-2 px-4 py-2.5 text-xs sm:text-sm font-semibold whitespace-nowrap transition-colors duration-150 ${
                  isSelected
                    ? "text-epm-deep"
                    : "text-ink-muted hover:text-ink"
                }`}
              >
                <span>{tab.label}</span>
                {tab.badge && (
                  <span
                    className={`rounded-full px-2 py-0.5 text-[11px] font-semibold tabular-nums ${
                      isSelected
                        ? "bg-epm-tint text-epm-deep"
                        : "bg-subtle text-ink-muted"
                    }`}
                  >
                    {tab.badge}
                  </span>
                )}
                {isSelected && (
                  <m.span
                    layoutId={`epm-section-tab-indicator-${baseId}`}
                    transition={SPRING_SNAPPY}
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-x-2 bottom-0 h-[2.5px] rounded-full bg-epm-primary"
                  />
                )}
              </button>
            );
          })}
        </div>
        {headerRight && <div className="shrink-0 pb-1.5 pr-1">{headerRight}</div>}
      </div>

      {/* Panels: no border/padding directly on the hidden="until-found" container */}
      <div>
        {tabs.map((tab, index) => {
          const isSelected = tab.id === activeTabId;
          const tabDomId = `${baseId}-tab-${tab.id}`;
          return (
            <div
              key={tab.id}
              ref={(el) => {
                panelRefs.current[index] = el;
              }}
              role="tabpanel"
              aria-labelledby={tabDomId}
              className="print-tab-panel"
              hidden={isSelected ? undefined : ("until-found" as unknown as boolean)}
            >
              <div className={isSelected ? "view-enter" : ""}>
                {tab.printTitle && (
                  <h2 className="print-only print-section-heading text-xs font-bold text-epm-deep uppercase tracking-wide mt-0 mb-2">
                    {tab.printTitle}
                  </h2>
                )}
                {tab.content}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}
