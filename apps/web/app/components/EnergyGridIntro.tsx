import { useCallback, useEffect, useRef, useState } from "react";
import { AnimatePresence, m } from "motion/react";
import { EASE_EXECUTIVE, prefersReducedMotion } from "~/lib/motion";
import { useLenisControl } from "./MotionProviders";

const SESSION_KEY = "energiq_intro_seen";
const HOLD_BEFORE_IRIS_MS = 2350;
const IRIS_EXIT_MS = 580;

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
  const [irisExiting, setIrisExiting] = useState<boolean>(false);
  const overlayRef = useRef<HTMLDivElement | null>(null);
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();

  const dismissNow = useCallback(() => {
    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors in restricted contexts.
    }
    setIrisExiting(false);
    setVisible(false);
  }, []);

  useEffect(() => {
    if (replayTick <= 0) return;
    if (prefersReducedMotion()) return;
    setIrisExiting(false);
    if (overlayRef.current) {
      overlayRef.current.style.webkitMaskImage = "";
      overlayRef.current.style.maskImage = "";
    }
    setVisible(true);
  }, [replayTick]);

  useEffect(() => {
    if (!visible) return;
    pauseLenis();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    setIrisExiting(false);
    if (overlayRef.current) {
      overlayRef.current.style.webkitMaskImage = "";
      overlayRef.current.style.maskImage = "";
    }

    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors.
    }

    let rafId = 0;
    let failsafeTimer = 0;

    const startIrisTimer = window.setTimeout(() => {
      setIrisExiting(true);
      const start = performance.now();

      const step = (now: number) => {
        const el = overlayRef.current;
        if (!el) return;
        const t = Math.min(1, (now - start) / IRIS_EXIT_MS);
        const eased = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2;
        const r = eased * 115;
        const feather = Math.min(8, r * 0.8);
        const mask = `radial-gradient(circle at 50% 50%, transparent ${r}%, black ${r + feather}%)`;
        el.style.webkitMaskImage = mask;
        el.style.maskImage = mask;
        if (t < 1) {
          rafId = window.requestAnimationFrame(step);
        } else {
          setIrisExiting(false);
          setVisible(false);
        }
      };

      rafId = window.requestAnimationFrame(step);
      failsafeTimer = window.setTimeout(() => {
        setIrisExiting(false);
        setVisible(false);
      }, IRIS_EXIT_MS + 80);
    }, HOLD_BEFORE_IRIS_MS);

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        dismissNow();
      }
    };
    window.addEventListener("keydown", onKeyDown);

    return () => {
      window.clearTimeout(startIrisTimer);
      if (failsafeTimer) window.clearTimeout(failsafeTimer);
      if (rafId) window.cancelAnimationFrame(rafId);
      window.removeEventListener("keydown", onKeyDown);
      document.body.style.overflow = prevOverflow;
      resumeLenis();
    };
  }, [visible, dismissNow, pauseLenis, resumeLenis]);

  return (
    <AnimatePresence>
      {visible && (
        <m.div
          ref={overlayRef}
          role="dialog"
          aria-modal="true"
          aria-label="Secuencia de inicio EnergiQ"
          initial={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          transition={{ duration: 0.2, ease: EASE_EXECUTIVE }}
          className="no-print fixed inset-0 z-[100] flex items-center justify-center bg-[#06110C] px-6 text-white select-none overflow-hidden"
        >
          {/* Ambient center emerald backlight (purely additive, zero transparency hole) */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute inset-0"
            style={{
              background:
                "radial-gradient(circle at 50% 50%, rgba(0, 232, 123, 0.14) 0%, rgba(6, 17, 12, 0) 52%)",
            }}
          />

          {/* Proposal C: Full-bleed concentric radar + 3 continuous AMI waveforms (exact 600x336 geometry) */}
          <svg
            viewBox="0 0 600 336"
            preserveAspectRatio="xMidYMid slice"
            className="pointer-events-none absolute inset-0 h-full w-full"
            aria-hidden="true"
          >
            <defs>
              <filter
                id="epmIntroGlow"
                filterUnits="userSpaceOnUse"
                x="-60"
                y="-40"
                width="720"
                height="420"
              >
                <feGaussianBlur stdDeviation="4" result="blur" />
                <feMerge>
                  <feMergeNode in="blur" />
                  <feMergeNode in="SourceGraphic" />
                </feMerge>
              </filter>
            </defs>

            <circle
              cx="300"
              cy="168"
              r="56"
              fill="none"
              stroke="rgba(0, 200, 107, 0.16)"
              strokeWidth="1"
            />
            <circle
              cx="300"
              cy="168"
              r="112"
              fill="none"
              stroke="rgba(0, 200, 107, 0.11)"
              strokeWidth="1"
              strokeDasharray="3 5"
            />
            <circle
              cx="300"
              cy="168"
              r="175"
              fill="none"
              stroke="rgba(255, 255, 255, 0.06)"
              strokeWidth="1"
            />

            {/* Base load (#00E87B) */}
            <m.path
              d="M -20 265 C 110 250, 200 190, 300 168 C 400 146, 490 168, 620 168"
              fill="none"
              stroke="#00E87B"
              strokeWidth="3"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.25 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 1.1, ease: EASE_EXECUTIVE }}
            />

            {/* Evening peak 18-21h (#F2C94C) */}
            <m.path
              d="M -20 68 C 115 80, 210 148, 300 168 C 395 188, 485 110, 620 168"
              fill="none"
              stroke="#F2C94C"
              strokeWidth="2.8"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.25 }}
              animate={{ pathLength: 1, opacity: 1 }}
              transition={{ duration: 1.18, delay: 0.1, ease: EASE_EXECUTIVE }}
            />

            {/* Solar AMI injection (#5EEAD4) */}
            <m.path
              d="M -20 172 C 95 120, 195 225, 300 168 C 405 115, 495 205, 620 168"
              fill="none"
              stroke="#5EEAD4"
              strokeWidth="2.2"
              strokeLinecap="round"
              filter="url(#epmIntroGlow)"
              initial={{ pathLength: 0, opacity: 0.25 }}
              animate={{ pathLength: 1, opacity: 0.95 }}
              transition={{ duration: 1.24, delay: 0.18, ease: EASE_EXECUTIVE }}
            />

            {/* Central Ignition Orb (pure CSS fill-box origin so scale stays locked to 300,168) */}
            <circle
              cx="300"
              cy="168"
              r="24"
              fill="rgba(0, 232, 123, 0.24)"
              className="epm-svg-origin-center"
              style={{
                animation:
                  "epm-intro-halo 0.9s cubic-bezier(0.22, 1, 0.36, 1) 0.72s both",
              }}
            />
            <circle
              cx="300"
              cy="168"
              r="7"
              fill="#F2C94C"
              className="epm-svg-origin-center"
              style={{
                animation:
                  "epm-intro-node 0.45s cubic-bezier(0.22, 1, 0.36, 1) 0.72s both",
              }}
            />
            {irisExiting && (
              <circle
                cx="300"
                cy="168"
                r="14"
                fill="none"
                stroke="#F2C94C"
                strokeWidth="2"
                className="epm-svg-origin-center"
                style={{
                  animation:
                    "epm-iris-shock 0.58s cubic-bezier(0.22, 1, 0.36, 1) forwards",
                }}
              />
            )}
          </svg>

          <button
            type="button"
            onClick={dismissNow}
            className="absolute top-6 end-6 sm:top-8 sm:end-8 z-30 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-black/40 backdrop-blur-sm px-4 py-1.5 text-xs sm:text-sm font-semibold text-white/90 hover:bg-white/15 transition-colors"
          >
            <span>Saltar</span>
            <kbd className="rounded bg-white/15 px-1.5 py-0.5 text-xs font-mono">ESC</kbd>
          </button>

          {/* Proportional floating center brand card matching Proposal C */}
          <div className="relative z-20 rounded-2xl border border-white/12 bg-[#06110C]/75 backdrop-blur-md px-7 py-5 sm:px-11 sm:py-7 lg:px-14 lg:py-8 text-center space-y-2.5 shadow-[0_24px_64px_rgba(0,0,0,0.55)]">
            <m.div
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.4, ease: EASE_EXECUTIVE }}
              className="text-xs sm:text-sm font-semibold uppercase tracking-[0.2em] text-[#8CF0BA]"
            >
              Grupo EPM · Red AMI Activa
            </m.div>
            <div className="overflow-hidden py-0.5">
              <m.p
                initial={{ clipPath: "inset(0 100% 0 0)", opacity: 0.35 }}
                animate={{ clipPath: "inset(0 0% 0 0)", opacity: 1 }}
                transition={{ duration: 0.75, delay: 0.55, ease: EASE_EXECUTIVE }}
                className="text-4xl sm:text-6xl lg:text-7xl font-extrabold tracking-tight text-white"
              >
                Energi<span className="text-[#00E87B]">Q</span>
              </m.p>
            </div>
            <m.p
              initial={{ opacity: 0, y: 6 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ duration: 0.45, delay: 0.92, ease: EASE_EXECUTIVE }}
              className="text-xs sm:text-base font-medium text-white/80 tracking-wide"
            >
              Del Medidor a la Acción · 100% Local
            </m.p>
          </div>
        </m.div>
      )}
    </AnimatePresence>
  );
}
