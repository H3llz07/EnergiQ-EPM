import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  type ReactNode,
} from "react";
import Lenis from "lenis";
import { LazyMotion, MotionConfig, domAnimation } from "motion/react";
import { prefersReducedMotion } from "~/lib/motion";

interface LenisContextValue {
  pause: () => void;
  resume: () => void;
  scrollTo: (target: number | string | HTMLElement) => void;
}

const noop = () => {};
const LenisContext = createContext<LenisContextValue>({
  pause: noop,
  resume: noop,
  scrollTo: noop,
});

export function useLenisControl(): LenisContextValue {
  return useContext(LenisContext);
}

export function MotionProviders({ children }: { children: ReactNode }) {
  const lenisRef = useRef<Lenis | null>(null);
  const pauseCountRef = useRef(0);

  useEffect(() => {
    if (typeof window === "undefined") return;
    if (typeof navigator !== "undefined" && /jsdom/i.test(navigator.userAgent)) return;
    if (prefersReducedMotion()) return;

    const lenis = new Lenis({
      duration: 1.0,
      easing: (t) => Math.min(1, 1.001 - Math.pow(2, -10 * t)),
      smoothWheel: true,
    });
    lenisRef.current = lenis;
    if (pauseCountRef.current > 0) {
      lenis.stop();
    }

    let rafId = 0;
    const raf = (time: number) => {
      lenis.raf(time);
      rafId = window.requestAnimationFrame(raf);
    };
    rafId = window.requestAnimationFrame(raf);

    const onBeforePrint = () => lenis.stop();
    const onAfterPrint = () => {
      if (pauseCountRef.current <= 0) lenis.start();
    };
    window.addEventListener("beforeprint", onBeforePrint);
    window.addEventListener("afterprint", onAfterPrint);

    return () => {
      window.removeEventListener("beforeprint", onBeforePrint);
      window.removeEventListener("afterprint", onAfterPrint);
      window.cancelAnimationFrame(rafId);
      lenis.destroy();
      lenisRef.current = null;
    };
  }, []);

  const pause = useCallback(() => {
    pauseCountRef.current += 1;
    lenisRef.current?.stop();
  }, []);

  const resume = useCallback(() => {
    pauseCountRef.current = Math.max(0, pauseCountRef.current - 1);
    if (pauseCountRef.current === 0) {
      lenisRef.current?.start();
    }
  }, []);

  const scrollTo = useCallback((target: number | string | HTMLElement) => {
    if (lenisRef.current) {
      lenisRef.current.scrollTo(target);
      return;
    }
    if (typeof target === "number") {
      window.scrollTo({ top: target });
    } else if (typeof target === "string") {
      document.querySelector(target)?.scrollIntoView();
    } else {
      target.scrollIntoView();
    }
  }, []);

  const value = useMemo<LenisContextValue>(
    () => ({ pause, resume, scrollTo }),
    [pause, resume, scrollTo],
  );

  return (
    <LazyMotion features={domAnimation} strict>
      <MotionConfig reducedMotion="user">
        <LenisContext.Provider value={value}>{children}</LenisContext.Provider>
      </MotionConfig>
    </LazyMotion>
  );
}
