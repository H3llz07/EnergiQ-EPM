import { useCallback, useEffect, useState } from "react";
import { ShieldCheck, Zap } from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { EASE_DIAGONAL_EXIT, EASE_EXECUTIVE, prefersReducedMotion } from "~/lib/motion";
import { useLenisControl } from "./MotionProviders";

const SESSION_KEY = "energiq_intro_seen";
const TOTAL_INTRO_MS = 2600;

interface EnergyGridIntroProps {
  replayTick: number;
}

function shouldAutoPlayOnMount(): boolean {
  if (typeof window === "undefined") return false;
  if (prefersReducedMotion()) return false;
  const params = new URLSearchParams(window.location.search);
  if (params.get("intro") === "1") return true;
  try {
    return window.sessionStorage.getItem(SESSION_KEY) !== "1";
  } catch {
    return false;
  }
}

export function EnergyGridIntro({ replayTick }: EnergyGridIntroProps) {
  const [visible, setVisible] = useState<boolean>(() => shouldAutoPlayOnMount());
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  const dismissNow = useCallback(() => {
    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors in restricted contexts.
    }
    setVisible(false);
  }, []);

  useEffect(() => {
    if (replayTick <= 0) return;
    if (prefersReducedMotion()) return;
    setVisible(true);
  }, [replayTick]);

  useEffect(() => {
    if (!visible) return;
    pauseLenis();
    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors.
    }

    const doneTimer = window.setTimeout(() => {
      setVisible(false);
    }, TOTAL_INTRO_MS);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        dismissNow();
      }
    };
    window.addEventListener("keydown", onKeyDown);

    return () => {
      window.clearTimeout(doneTimer);
      window.removeEventListener("keydown", onKeyDown);
      resumeLenis();
    };
  }, [visible, dismissNow, pauseLenis, resumeLenis]);

  return (
    <AnimatePresence>
      {visible && (
        <m.div
          role="dialog"
          aria-modal="true"
          aria-label="Secuencia de inicio EnergiQ"
          initial={{ opacity: 1, clipPath: "polygon(0 0, 100% 0, 100% 100%, 0 100%)" }}
          exit={{
            opacity: 0,
            clipPath: "polygon(100% 0, 100% 0, 100% 100%, 100% 0)",
          }}
          transition={{ duration: 0.55, ease: EASE_DIAGONAL_EXIT }}
          className="no-print fixed inset-0 z-[100] flex items-center justify-center bg-[#081410] px-6 text-white select-none overflow-hidden"
        >
          {/* Subtle technical grid */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0 opacity-35"
            style={{
              backgroundImage:
                "linear-gradient(to right, rgba(0, 200, 107, 0.1) 1px, transparent 1px), linear-gradient(to bottom, rgba(0, 200, 107, 0.1) 1px, transparent 1px)",
              backgroundSize: "40px 40px",
            }}
          />

          <button
            type="button"
            onClick={dismissNow}
            className="absolute top-6 end-6 sm:top-9 sm:end-9 z-20 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/5 px-3.5 py-1.5 text-xs font-semibold text-white/90 hover:bg-white/15 transition-colors"
          >
            <span>Saltar</span>
            <kbd className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-mono">ESC</kbd>
          </button>

          {/* Concepto C: Haz de Telemetría */}
          <div className="relative z-10 w-full max-w-lg space-y-6 text-center">
            <m.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, ease: EASE_EXECUTIVE }}
              className="inline-flex items-center gap-2 rounded-full border border-[#00C86B]/35 bg-[#00C86B]/10 px-3.5 py-1 text-[11px] font-semibold tracking-wider uppercase text-[#7EE8B0]"
            >
              <Zap className="size-3.5 text-[#F2C94C]" aria-hidden="true" />
              <span>Grupo EPM · Haz de Telemetría AMI</span>
            </m.div>

            {/* Converging 3 AMI waveforms -> Focal Node */}
            <div className="relative rounded-2xl border border-white/10 bg-black/30 px-4 py-4">
              <svg
                viewBox="0 0 420 110"
                className="w-full h-24 overflow-visible"
                aria-hidden="true"
              >
                {/* Base load (#00C86B) */}
                <m.path
                  d="M12 82 C 90 78, 160 66, 210 55 C 270 42, 340 52, 408 55"
                  fill="none"
                  stroke="#00C86B"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  initial={{ pathLength: 0, opacity: 0.3 }}
                  animate={{ pathLength: 1, opacity: 1 }}
                  transition={{ duration: 1.05, ease: EASE_EXECUTIVE }}
                />
                {/* Evening peak 18-21h (#F2C94C) */}
                <m.path
                  d="M12 24 C 95 28, 155 48, 210 55 C 265 62, 330 22, 408 55"
                  fill="none"
                  stroke="#F2C94C"
                  strokeWidth="2.4"
                  strokeLinecap="round"
                  initial={{ pathLength: 0, opacity: 0.3 }}
                  animate={{ pathLength: 1, opacity: 1 }}
                  transition={{ duration: 1.15, delay: 0.12, ease: EASE_EXECUTIVE }}
                />
                {/* Solar AMI injection (#5EEAD4) */}
                <m.path
                  d="M12 56 C 85 56, 150 92, 210 55 C 275 18, 340 76, 408 55"
                  fill="none"
                  stroke="#5EEAD4"
                  strokeWidth="2.0"
                  strokeLinecap="round"
                  initial={{ pathLength: 0, opacity: 0.25 }}
                  animate={{ pathLength: 1, opacity: 0.95 }}
                  transition={{ duration: 1.2, delay: 0.2, ease: EASE_EXECUTIVE }}
                />

                {/* Focal Convergence Node */}
                <m.circle
                  cx="210"
                  cy="55"
                  r="14"
                  fill="rgba(0, 200, 107, 0.18)"
                  initial={{ scale: 0, opacity: 0 }}
                  animate={{ scale: [0, 1.35, 1], opacity: [0, 0.9, 0.55] }}
                  transition={{ duration: 0.8, delay: 0.75, ease: EASE_EXECUTIVE }}
                />
                <m.circle
                  cx="210"
                  cy="55"
                  r="5.5"
                  fill="#F2C94C"
                  initial={{ scale: 0 }}
                  animate={{ scale: 1 }}
                  transition={{ duration: 0.4, delay: 0.75, ease: EASE_EXECUTIVE }}
                />
              </svg>
            </div>

            {/* Clip Reveal of Brand Title */}
            <div className="space-y-2 overflow-hidden">
              <m.p
                initial={{ clipPath: "inset(0 100% 0 0)", opacity: 0.4 }}
                animate={{ clipPath: "inset(0 0% 0 0)", opacity: 1 }}
                transition={{ duration: 0.75, delay: 0.55, ease: EASE_EXECUTIVE }}
                className="font-editorial text-4xl sm:text-5xl font-bold tracking-tight text-white"
              >
                Energi<span className="text-[#00C86B]">Q</span>
              </m.p>
              <m.p
                initial={{ opacity: 0, y: 6 }}
                animate={{ opacity: 1, y: 0 }}
                transition={{ duration: 0.5, delay: 0.95, ease: EASE_EXECUTIVE }}
                className="text-xs sm:text-sm font-medium text-white/75 tracking-wide"
              >
                Del Medidor a la Acción · Analítica 100% Local
              </m.p>
            </div>

            <m.div
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              transition={{ duration: 0.4, delay: 1.15 }}
              className="flex items-center justify-center gap-4 text-[11px] font-mono text-white/70 tabular-nums"
            >
              <span className="text-[#00C86B]">● Carga base</span>
              <span className="text-[#F2C94C]">● Punta 18–21h</span>
              <span className="text-[#5EEAD4]">● Solar AMI</span>
              <span className="inline-flex items-center gap-1 text-white/85">
                <ShieldCheck className="size-3.5 text-[#00C86B]" aria-hidden="true" />
                LOCAL
              </span>
            </m.div>
          </div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
