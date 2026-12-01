import { useCallback, useEffect, useState } from "react";
import { ShieldCheck, Zap } from "lucide-react";

const SESSION_KEY = "energiq_intro_seen";
const BOOT_SEQUENCE_MS = 1050;
const EXIT_REVEAL_MS = 420;

interface EnergyGridIntroProps {
  replayTick: number;
}

function shouldSkipMotion(): boolean {
  if (typeof window === "undefined") return true;
  if (typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

function shouldAutoPlayOnMount(): boolean {
  if (typeof window === "undefined") return false;
  if (shouldSkipMotion()) return false;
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
  const [exiting, setExiting] = useState<boolean>(false);

  const dismissNow = useCallback(() => {
    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors in restricted contexts.
    }
    setExiting(false);
    setVisible(false);
  }, []);

  // Manual replay triggered from footer button
  useEffect(() => {
    if (replayTick <= 0) return;
    if (shouldSkipMotion()) return;
    setExiting(false);
    setVisible(true);
  }, [replayTick]);

  // Sequence timer -> clip-path reveal -> unmount
  useEffect(() => {
    if (!visible) return;
    try {
      window.sessionStorage.setItem(SESSION_KEY, "1");
    } catch {
      // Ignore storage errors.
    }

    const exitTimer = window.setTimeout(() => {
      setExiting(true);
    }, BOOT_SEQUENCE_MS);

    const doneTimer = window.setTimeout(() => {
      setVisible(false);
      setExiting(false);
    }, BOOT_SEQUENCE_MS + EXIT_REVEAL_MS);

    return () => {
      window.clearTimeout(exitTimer);
      window.clearTimeout(doneTimer);
    };
  }, [visible]);

  // Escape key instant skip
  useEffect(() => {
    if (!visible) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        dismissNow();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [visible, dismissNow]);

  if (!visible) return null;

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Secuencia de inicio EnergiQ"
      data-exiting={exiting ? "true" : "false"}
      className="hud-boot-overlay no-print fixed inset-0 z-[100] flex items-center justify-center px-6 text-white select-none"
    >
      <div className="hud-grid-bg pointer-events-none absolute inset-0 opacity-55" aria-hidden="true" />

      {/* Corner tactical brackets */}
      <div
        className="pointer-events-none absolute inset-5 sm:inset-8 border border-[#008F4C]/25 rounded-2xl"
        aria-hidden="true"
      >
        <span className="absolute -top-px -start-px h-5 w-5 border-t-2 border-s-2 border-[#008F4C] rounded-tl-xl" />
        <span className="absolute -top-px -end-px h-5 w-5 border-t-2 border-e-2 border-[#F2C94C] rounded-tr-xl" />
        <span className="absolute -bottom-px -start-px h-5 w-5 border-b-2 border-s-2 border-[#F2C94C] rounded-bl-xl" />
        <span className="absolute -bottom-px -end-px h-5 w-5 border-b-2 border-e-2 border-[#008F4C] rounded-br-xl" />
      </div>

      {/* Skip control */}
      <button
        type="button"
        onClick={dismissNow}
        className="absolute top-7 end-7 sm:top-10 sm:end-10 z-10 inline-flex items-center gap-1.5 rounded-full border border-white/20 bg-white/5 px-3.5 py-1.5 text-xs font-semibold text-white/90 hover:bg-white/15 transition-colors"
      >
        <span>Saltar</span>
        <kbd className="rounded bg-white/15 px-1.5 py-0.5 text-[10px] font-mono">ESC</kbd>
      </button>

      {/* Center HUD Console */}
      <div className="relative z-10 w-full max-w-md space-y-6 text-center">
        <div className="inline-flex items-center gap-2 rounded-full border border-[#008F4C]/45 bg-[#008F4C]/15 px-3.5 py-1 text-[11px] font-semibold tracking-wider uppercase text-[#7EE8B0]">
          <Zap className="size-3.5 text-[#F2C94C]" aria-hidden="true" />
          <span>Grupo EPM · Telemetría AMI Local</span>
        </div>

        <div className="space-y-2">
          <p className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white">
            Energi<span className="text-[#00C86B]">Q</span>
          </p>
          <p className="text-xs sm:text-sm font-medium text-white/70 tracking-wide">
            Del Medidor a la Acción
          </p>
        </div>

        {/* Animated SVG AMI load curve */}
        <div className="rounded-xl border border-white/10 bg-black/30 px-4 py-3">
          <svg
            viewBox="0 0 360 64"
            className="w-full h-14 overflow-visible"
            aria-hidden="true"
          >
            <line x1="0" y1="54" x2="360" y2="54" stroke="rgba(255,255,255,0.12)" strokeWidth="1" />
            <rect
              x="228"
              y="6"
              width="66"
              height="48"
              rx="4"
              fill="rgba(242,201,76,0.12)"
              stroke="rgba(242,201,76,0.35)"
              strokeDasharray="3 3"
            />
            <path
              d="M6 46 L42 44 L78 46 L112 36 L146 32 L182 34 L216 26 L246 12 L268 10 L292 22 L326 38 L354 44"
              fill="none"
              stroke="#00C86B"
              strokeWidth="2.6"
              strokeLinecap="round"
              strokeLinejoin="round"
              className="hud-wave-trace"
            />
            <circle cx="268" cy="10" r="4.5" fill="#F2C94C" />
          </svg>
          <div className="mt-2 h-1 w-full rounded-full bg-white/10 overflow-hidden">
            <div className="hud-progress-bar h-full w-full rounded-full bg-gradient-to-r from-[#008F4C] via-[#00C86B] to-[#F2C94C]" />
          </div>
        </div>

        {/* Telemetry lines */}
        <ul className="space-y-1.5 text-left text-[11px] font-mono text-white/75 tabular-nums max-w-xs mx-auto">
          <li className="hud-line-1 flex items-center justify-between">
            <span>[01] AMI 24H CURVE SYNC</span>
            <span className="text-[#7EE8B0]">OK</span>
          </li>
          <li className="hud-line-2 flex items-center justify-between">
            <span>[02] ICE PEER + TARIFF AXIS</span>
            <span className="text-[#7EE8B0]">READY</span>
          </li>
          <li className="hud-line-3 flex items-center justify-between">
            <span>[03] EL NIÑO MW/GWH ENGINE</span>
            <span className="text-[#F2C94C] inline-flex items-center gap-1">
              <ShieldCheck className="size-3" aria-hidden="true" />
              LOCAL
            </span>
          </li>
        </ul>
      </div>
    </div>
  );
}
