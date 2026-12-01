import { useEffect, useRef, useState } from "react";

function prefersReducedMotionOrTest(): boolean {
  if (typeof window === "undefined" || typeof window.requestAnimationFrame !== "function") {
    return true;
  }
  if (typeof window.matchMedia !== "function") {
    return true;
  }
  return window.matchMedia("(prefers-reduced-motion: reduce)").matches;
}

/**
 * Smoothly interpolates numeric KPI values using requestAnimationFrame.
 * Falls back immediately to the target value under reduced motion or jsdom tests.
 */
export function useAnimatedNumber(target: number, durationMs = 280): number {
  const [display, setDisplay] = useState<number>(target);
  const fromRef = useRef<number>(target);

  useEffect(() => {
    if (!Number.isFinite(target) || prefersReducedMotionOrTest() || durationMs <= 0) {
      fromRef.current = target;
      setDisplay(target);
      return;
    }

    const startValue = fromRef.current;
    if (Math.abs(target - startValue) < 1e-6) {
      setDisplay(target);
      return;
    }

    let rafId = 0;
    const startTime = performance.now();

    const step = (now: number) => {
      const elapsed = now - startTime;
      const progress = Math.min(1, elapsed / durationMs);
      const eased = 1 - Math.pow(1 - progress, 3);
      const current = startValue + (target - startValue) * eased;
      fromRef.current = current;
      setDisplay(current);

      if (progress < 1) {
        rafId = window.requestAnimationFrame(step);
      } else {
        fromRef.current = target;
        setDisplay(target);
      }
    };

    rafId = window.requestAnimationFrame(step);
    return () => {
      window.cancelAnimationFrame(rafId);
    };
  }, [target, durationMs]);

  return display;
}
