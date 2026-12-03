import { useCallback, useEffect, useState } from "react";
import { AnimatePresence, m, type TargetAndTransition } from "motion/react";
import { EASE_EXECUTIVE, prefersReducedMotion } from "~/lib/motion";
import { useLenisControl } from "./MotionProviders";

const SESSION_KEY = "energiq_intro_seen";
const TOTAL_INTRO_MS = 2500;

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
          initial={{ opacity: 1, "--iris-r": "0%" } as TargetAndTransition}
          exit={{ opacity: [1, 1, 0], "--iris-r": "115%" } as TargetAndTransition}
          transition={{ duration: 0.58, ease: EASE_EXECUTIVE }}
          className="no-print epm-iris-mask fixed inset-0 z-[100] flex items-center justify-center bg-[#06110C] px-6 text-white select-none overflow-hidden"
        >
          {/* Proposal C: Full-bleed concentric radar + 3 continuous AMI waveforms */}
          <svg
            viewBox="0 0 1200 680"
            preserveAspectRatio="xMidYMid slice"
            className="pointer-events-none absolute inset-0 h-full w-full"
            aria-hidden="true"
          >
            <defs>
              <filter id="epmIntroGlow" x="-20%" y="-30%" width="140%" height="160%">
                <feGaussianBlur stdDeviation="4" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <circle
              cx="600"
              cy="340"
              r="112"
              fill="none"
              stroke="rgba(0, 200, 107, 0.14)"
              strokeWidth="1.2"
            />
            <circle
              cx="600"
              cy="340"
              r="224"
              fill="none"
              stroke="rgba(0, 200, 107, 0.09)"
              strokeWidth="1.2"
              strokeDasharray="4 6"
            />
            <circle
              cx="600"
              cy="340"
              r="350"
              fill="none"
              stroke="rgba(255, 255, 255, 0.05)"
              strokeWidth="1"
            />

            {/* Base load (#00E87B) */}
            <m.path
              d="M -40 530 C 220 500, 400 385, 600 340 C 800 295, 980 340, 1240 340"
              fill="none"
              stroke="#00E87B"
              strokeWidth="3.2"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.25 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 1.1, ease: EASE_EXECUTIVE }}
            />

            {/* Evening peak 18-21h (#F2C94C) */}
            <m.path
              d="M -40 140 C 230 165, 420 300, 600 340 C 790 380, 970 220, 1240 340"
              fill="none"
              stroke="#F2C94C"
              strokeWidth="3"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.25 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 1.18, delay: 0.1, ease: EASE_EXECUTIVE }}
            />

            {/* Solar AMI injection (#5EEAD4) */}
            <m.path
              d="M -40 348 C 190 245, 390 455, 600 340 C 810 230, 990 415, 1240 340"
              fill="none"
              stroke="#5EEAD4"
              strokeWidth="2.4"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.2 }}
              animate={{ pathLength: 1, opacity: 0.95 }}
              transition={{ duration: 1.24, delay: 0.18, ease: EASE_EXECUTIVE }}
            />

            {/* Central Ignition Orb */}
            <m.circle
              cx="600"
              cy="340"
              r="42"
              fill="rgba(0, 232, 123, 0.2)"
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: [0, 1.35, 1], opacity: [0, 0.85, 0.5] }}
              transition={{ duration: 0.9, delay: 0.72, ease: EASE_EXECUTIVE }}
            />
            <m.circle
              cx="600"
              cy="340"
              r="11"
              fill="#F2C94C"
              initial={{ scale: 0, opacity: 0 }}
              animate={{ scale: 1, opacity: 1 }}
              transition={{ duration: 0.45, delay: 0.72, ease: EASE_EXECUTIVE }}
            />
          </svg>

          <button
            type="button"
            onClick={dismissNow}
            className="absolute top-6 end-6 sm:top-9 sm:end-9 z-20 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-black/35 backdrop-blur-sm px-3.5 py-1.5 text-xs font-semibold text-white/90 hover:bg-white/15 transition-colors"
          >
            <span>Saltar</span>
            <kbd className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-mono">ESC</kbd>
          </button>

          {/* Clean floating center brand card */}
          <div className="relative z-10 rounded-2xl border border-white/10 bg-[#06110C]/65 backdrop-blur-md px-6 py-5 sm:px-8 sm:py-6 text-center space-y-2 shadow-[0_20px_50px_rgba(0,0,0,0.45)]">
            <m.p
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: EASE_EXECUTIVE }}
              className="text-xs font-semibold uppercase tracking-[0.2em] text-[#8CF0BA]"
            >
              Grupo EPM · Red AMI Activa
            </m.p>
            <div className="overflow-hidden">
              <m.p
                initial={{ clipPath: "inset(0 100% 0 0)", opacity: 0.35 }}
                animate={{ clipPath: "inset(0 0% 0 0)", opacity: 1 }}
                transition={{ duration: 0.75, delay: 0.52, ease: EASE_EXECUTIVE }}
                className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white"
              >
                Energi<span className="text-[#00E87B]">Q</span>
              </m.p>
            </div>
            <m.p
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, delay: 0.9, ease: EASE_EXECUTIVE }}
              className="text-xs sm:text-sm font-medium text-white/80 tracking-wide"
            >
              Del Medidor a la Acción · 100% Local
            </m.p>
          </div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
