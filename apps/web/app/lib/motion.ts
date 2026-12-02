import { useEffect, useState } from "react";

export const SPRING_SNAPPY = {
  type: "spring",
  stiffness: 420,
  damping: 32,
  mass: 0.8,
} as const;

export const SPRING_SHEET = {
  type: "spring",
  stiffness: 340,
  damping: 34,
  mass: 0.9,
} as const;

export const EASE_EXECUTIVE = [0.22, 1, 0.36, 1] as const;
export const EASE_DIAGONAL_EXIT = [0.76, 0, 0.24, 1] as const;

export function prefersReducedMotion(): boolean {
  if (typeof window === "undefined") return true;
  if (typeof window.matchMedia !== "function") return true;
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

export function shouldAnimateCharts(): boolean {
  if (typeof window === "undefined") return false;
  if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent)) return false;
  return !prefersReducedMotion();
}

export function useAnimatedNumber(
  target: number,
  { durationMs = 520, decimals = 0 }: { durationMs?: number; decimals?: number } = {},
): number {
  const [value, setValue] = useState<number>(target);

  useEffect(() => {
    if (!Number.isFinite(target)) {
      setValue(0);
      return;
    }
    if (!shouldAnimateCharts() || typeof window.requestAnimationFrame !== "function") {
      setValue(Number(target.toFixed(decimals)));
      return;
    }

    const startValue = value;
    const delta = target - startValue;
    if (Math.abs(delta) < 1e-6) {
      setValue(Number(target.toFixed(decimals)));
      return;
    }

    let rafId = 0;
    const startedAt = performance.now();

    const step = (now: number) => {
      const elapsed = now - startedAt;
      const t = Math.min(1, elapsed / durationMs);
      // Cubic ease-out
      const eased = 1 - Math.pow(1 - t, 3);
      const next = startValue + delta * eased;
      setValue(Number(next.toFixed(decimals)));
      if (t < 1) {
        rafId = window.requestAnimationFrame(step);
      }
    };

    rafId = window.requestAnimationFrame(step);
    return () => window.cancelAnimationFrame(rafId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [target, durationMs, decimals]);

  return value;
}
