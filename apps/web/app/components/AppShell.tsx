import { useEffect, useLayoutEffect, useRef, useState, type ReactNode } from "react";
import {
  BarChart3,
  Building2,
  ChevronLeft,
  ChevronRight,
  ClipboardCheck,
  Home,
  LayoutDashboard,
  LogOut,
  Menu,
  Sun,
  Users,
  X,
} from "lucide-react";
import { AnimatePresence, m } from "motion/react";
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import { useAppState } from "~/context/AppStateContext";
import { useWorkspaceShell } from "~/context/WorkspaceShellContext";
import { SPRING_SHEET, SPRING_SNAPPY } from "~/lib/motion";
import { BrandLogo } from "./BrandLogo";
import { DemoBanner } from "./DemoBanner";
import { useLenisControl } from "./MotionProviders";

interface AppShellProps {
  title: string;
  subtitle?: string;
  headerActions?: ReactNode;
  children: ReactNode;
}

const EPM_NAV_ITEMS = [
  { to: "/epm", label: "Resumen Ejecutivo", icon: LayoutDashboard, end: true },
  { to: "/epm/el-nino", label: "Simulador El Niño", icon: Sun, end: false },
  { to: "/epm/clientes", label: "Cartera Prioritaria", icon: Users, end: false },
  { to: "/epm/auditoria", label: "Auditoría Metodológica", icon: ClipboardCheck, end: false },
];

const HOUSEHOLD_ANCHORS = [
  { href: "#resumen-ice", label: "ICE y Riesgo Tarifario" },
  { href: "#curva-24h", label: "Curva horaria 24h" },
  { href: "#usos-finales", label: "Usos finales (2 capas)" },
  { href: "#simulador-acciones", label: "Simulador de acciones" },
  { href: "#explicador-local", label: "Explicador narrativo" },
];

const useIsomorphicLayoutEffect = typeof window !== "undefined" ? useLayoutEffect : useEffect;

export function WorkspaceChrome({ title, subtitle, headerActions, children }: AppShellProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    dataStatus,
    lastHouseholdId,
    lastEpmRoute,
    setLastEpmRoute,
    sidebarCollapsed,
    setSidebarCollapsed,
  } = useAppState();
  const { pause: pauseLenis, resume: resumeLenis } = useLenisControl();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const openMenuBtnRef = useRef<HTMLButtonElement>(null);
  const closeMenuBtnRef = useRef<HTMLButtonElement>(null);

  const isHouseholdMode = location.pathname.startsWith("/hogar");
  const targetHouseholdId = lastHouseholdId || dataStatus?.default_household_id || "";

  useEffect(() => {
    if (location.pathname.startsWith("/epm")) {
      setLastEpmRoute(`${location.pathname}${location.search}`);
    }
  }, [location.pathname, location.search, setLastEpmRoute]);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    if (!mobileMenuOpen) return;
    pauseLenis();
    closeMenuBtnRef.current?.focus();

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileMenuOpen(false);
        openMenuBtnRef.current?.focus();
      }
    };
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      resumeLenis();
    };
  }, [mobileMenuOpen, pauseLenis, resumeLenis]);

  const handleSwitchMode = (target: "epm" | "hogar") => {
    if (target === "epm" && isHouseholdMode) {
      navigate(lastEpmRoute || "/epm");
    } else if (target === "hogar" && !isHouseholdMode && targetHouseholdId) {
      navigate(`/hogar/${targetHouseholdId}`);
    }
  };

  const handleAnchorSelect = (href: string, isMobile: boolean) => {
    if (isMobile) {
      setMobileMenuOpen(false);
    }
    window.dispatchEvent(new CustomEvent("energiq:household-anchor", { detail: { href } }));
  };

  const renderNavContent = (collapsed: boolean, isMobile = false) => (
    <div className="flex flex-col h-full">
      <div
        className={`h-16 px-4 border-b border-border-epm flex items-center ${
          collapsed ? "justify-center" : "justify-between"
        }`}
      >
        <Link
          to="/"
          aria-label="Ir a portada de EnergiQ"
          className="focus-visible:rounded-lg"
        >
          <BrandLogo compact={collapsed} />
        </Link>
        {!collapsed && !isMobile && (
          <button
            type="button"
            onClick={() => setSidebarCollapsed(true)}
            aria-label="Colapsar barra lateral"
            className="hidden lg:flex size-8 rounded-lg items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150"
          >
            <ChevronLeft className="size-4" strokeWidth={2} aria-hidden="true" />
          </button>
        )}
      </div>

      {collapsed && !isMobile && (
        <div className="hidden lg:flex justify-center pt-3">
          <button
            type="button"
            onClick={() => setSidebarCollapsed(false)}
            aria-label="Expandir barra lateral"
            className="size-8 rounded-lg flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150"
          >
            <ChevronRight className="size-4" strokeWidth={2} aria-hidden="true" />
          </button>
        </div>
      )}

      <nav aria-label="Principal" className="flex-1 px-3 py-4 space-y-6 overflow-y-auto">
        {!isHouseholdMode ? (
          <div className="space-y-1">
            {!collapsed && (
              <p className="px-3 pb-1.5 text-xs font-semibold text-ink-muted">
                Gestión de Cartera EPM
              </p>
            )}
            <ul className="space-y-1">
              {EPM_NAV_ITEMS.map(({ to, label, icon: Icon, end }) => (
                <li key={to} className="relative">
                  <NavLink
                    to={to}
                    end={end}
                    aria-label={collapsed ? label : undefined}
                    className={({ isActive }) =>
                      `relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors duration-150 ${
                        collapsed ? "justify-center px-2" : ""
                      } ${
                        isActive
                          ? "text-white"
                          : "text-ink-muted hover:text-ink hover:bg-subtle"
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && (
                          <m.span
                            layoutId={
                              isMobile ? "epm-mobile-sidebar-indicator" : "epm-sidebar-active-indicator"
                            }
                            transition={SPRING_SNAPPY}
                            aria-hidden="true"
                            className="absolute inset-0 rounded-xl bg-epm-deep shadow-xs"
                          />
                        )}
                        <Icon
                          className="relative z-10 size-[18px] shrink-0"
                          strokeWidth={1.9}
                          aria-hidden="true"
                        />
                        {!collapsed && <span className="relative z-10 truncate">{label}</span>}
                      </>
                    )}
                  </NavLink>
                </li>
              ))}
            </ul>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="space-y-1">
              {!collapsed && (
                <p className="px-3 pb-1.5 text-xs font-semibold text-ink-muted">
                  Vista Cliente Residencial
                </p>
              )}
              {targetHouseholdId && (
                <NavLink
                  to={`/hogar/${targetHouseholdId}`}
                  aria-label={collapsed ? `Ficha ${targetHouseholdId}` : undefined}
                  className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium bg-epm-deep text-white ${
                    collapsed ? "justify-center px-2" : ""
                  }`}
                >
                  <Home className="size-[18px] shrink-0" strokeWidth={1.9} aria-hidden="true" />
                  {!collapsed && (
                    <span className="truncate tabular-nums">Ficha {targetHouseholdId}</span>
                  )}
                </NavLink>
              )}
            </div>

            {!collapsed && (
              <div className="space-y-1">
                <p className="px-3 pb-1 text-xs font-semibold text-ink-muted">
                  Secciones de la ficha
                </p>
                <ul className="space-y-1">
                  {HOUSEHOLD_ANCHORS.map((item) => (
                    <li key={item.href}>
                      <a
                        href={item.href}
                        onClick={() => handleAnchorSelect(item.href, isMobile)}
                        className="flex items-center gap-2.5 rounded-lg px-3 py-2 text-xs font-medium text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150"
                      >
                        <BarChart3 className="size-3.5 text-epm-mid shrink-0" aria-hidden="true" />
                        <span>{item.label}</span>
                      </a>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        )}
      </nav>

      <div className="p-3 border-t border-border-epm space-y-1">
        <Link
          to="/ingresar"
          aria-label={collapsed ? "Selector de perfil" : undefined}
          className={`flex items-center gap-2.5 rounded-xl px-3 py-2 text-xs font-medium text-ink-muted hover:text-ink hover:bg-subtle transition-colors duration-150 ${
            collapsed ? "justify-center px-2" : ""
          }`}
        >
          <LogOut className="size-4 shrink-0" strokeWidth={1.8} aria-hidden="true" />
          {!collapsed && <span>Selector de perfil</span>}
        </Link>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-canvas text-ink">
      <a
        href="#main-content"
        className="visually-hidden fixed top-3 start-3 z-50 rounded-lg bg-epm-deep px-3 py-2 text-xs font-semibold text-white shadow-md"
      >
        Ir al contenido principal
      </a>

      <DemoBanner />

      <div className="flex flex-1 min-h-0">
        {/* Desktop Collapsible Sticky Sidebar (window-level Lenis scroll) */}
        <aside
          className={`no-print hidden lg:flex flex-col shrink-0 bg-surface border-e border-border-epm transition-[width] duration-200 ease-[var(--ease-drawer)] ${
            sidebarCollapsed ? "w-[72px]" : "w-[256px]"
          }`}
        >
          <div className="sticky top-0 flex flex-col h-dvh min-h-0">
            {renderNavContent(sidebarCollapsed)}
          </div>
        </aside>

        {/* Accessible Motion Mobile Navigation Drawer */}
        <AnimatePresence>
          {mobileMenuOpen && (
            <div
              id="mobile-nav-drawer"
              role="dialog"
              aria-modal="true"
              aria-label="Menú principal"
              className="no-print fixed inset-0 z-50 lg:hidden flex"
            >
              <m.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.2 }}
                onClick={() => {
                  setMobileMenuOpen(false);
                  openMenuBtnRef.current?.focus();
                }}
                aria-hidden="true"
                className="fixed inset-0 bg-[#14201A]/35 backdrop-blur-[1px]"
              />
              <m.div
                initial={{ x: "-100%" }}
                animate={{ x: 0 }}
                exit={{ x: "-100%" }}
                transition={SPRING_SHEET}
                className="relative z-10 w-[272px] max-w-[82vw] h-svh bg-surface border-e border-border-epm shadow-[var(--shadow-elevated)] flex flex-col"
              >
                <button
                  ref={closeMenuBtnRef}
                  type="button"
                  onClick={() => {
                    setMobileMenuOpen(false);
                    openMenuBtnRef.current?.focus();
                  }}
                  aria-label="Cerrar menú"
                  className="absolute top-3.5 end-3.5 size-9 rounded-full flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle"
                >
                  <X className="size-4" strokeWidth={2} aria-hidden="true" />
                </button>
                {renderNavContent(false, true)}
              </m.div>
            </div>
          )}
        </AnimatePresence>

        {/* Main Workspace Column */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="no-print sticky top-0 z-30 h-14 bg-surface/95 backdrop-blur-xs border-b border-border-epm px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button
                ref={openMenuBtnRef}
                type="button"
                onClick={() => setMobileMenuOpen(true)}
                aria-label="Abrir menú"
                aria-expanded={mobileMenuOpen}
                aria-controls="mobile-nav-drawer"
                className="lg:hidden size-10 rounded-xl border border-border-epm flex items-center justify-center text-ink hover:bg-subtle shrink-0"
              >
                <Menu className="size-5" strokeWidth={1.9} aria-hidden="true" />
              </button>
              <div className="min-w-0">
                <h1 className="text-base sm:text-lg font-bold text-ink truncate">{title}</h1>
                {subtitle && (
                  <p className="hidden sm:block text-xs text-ink-muted truncate">{subtitle}</p>
                )}
              </div>
            </div>

            {/* 1-Click Mode Switcher (Modo EPM <-> Modo Hogar) */}
            <div className="flex items-center gap-3 shrink-0">
              <div
                role="group"
                aria-label="Cambiar perfil activo"
                className="inline-flex items-center rounded-full bg-subtle border border-border-epm p-1"
              >
                <button
                  type="button"
                  onClick={() => handleSwitchMode("epm")}
                  aria-pressed={!isHouseholdMode}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 sm:px-3.5 py-1.5 text-xs font-semibold transition-[background-color,color,transform] duration-150 ease-out active:scale-[0.96] ${
                    !isHouseholdMode
                      ? "bg-epm-deep text-white shadow-xs"
                      : "text-ink-muted hover:text-ink"
                  }`}
                >
                  <Building2 className="size-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
                  <span>Modo EPM</span>
                </button>
                <button
                  type="button"
                  onClick={() => handleSwitchMode("hogar")}
                  aria-pressed={isHouseholdMode}
                  disabled={!isHouseholdMode && !targetHouseholdId}
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 sm:px-3.5 py-1.5 text-xs font-semibold transition-[background-color,color,transform] duration-150 ease-out active:scale-[0.96] disabled:opacity-50 ${
                    isHouseholdMode
                      ? "bg-epm-deep text-white shadow-xs"
                      : "text-ink-muted hover:text-ink"
                  }`}
                >
                  <Home className="size-3.5 shrink-0" strokeWidth={2} aria-hidden="true" />
                  <span>Modo Hogar</span>
                </button>
              </div>
            </div>
          </header>

          {headerActions && (
            <div className="no-print bg-canvas border-b border-border-epm/80 px-4 sm:px-6 lg:px-8 py-2.5">
              <div className="max-w-[1280px] mx-auto">{headerActions}</div>
            </div>
          )}

          <main
            id="main-content"
            tabIndex={-1}
            className="flex-1 px-4 sm:px-6 lg:px-8 py-5 sm:py-6 print-full-width focus:outline-none"
          >
            <div className="max-w-[1280px] mx-auto space-y-5">{children}</div>
          </main>
        </div>
      </div>
    </div>
  );
}

export function AppShell({ title, subtitle, headerActions, children }: AppShellProps) {
  const workspaceShell = useWorkspaceShell();

  useIsomorphicLayoutEffect(() => {
    if (!workspaceShell) return;
    workspaceShell.setHeaderMeta({ title, subtitle, headerActions });
  }, [workspaceShell, title, subtitle, headerActions]);

  if (workspaceShell?.isInsideWorkspaceLayout) {
    return <>{children}</>;
  }

  return (
    <WorkspaceChrome title={title} subtitle={subtitle} headerActions={headerActions}>
      {children}
    </WorkspaceChrome>
  );
}
