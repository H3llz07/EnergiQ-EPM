import { useEffect, useRef, useState, type ReactNode } from "react";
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
import { Link, NavLink, useLocation, useNavigate } from "react-router";
import { useAppState } from "~/context/AppStateContext";
import { BrandLogo } from "./BrandLogo";
import { DemoBanner } from "./DemoBanner";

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

export function AppShell({ title, subtitle, headerActions, children }: AppShellProps) {
  const location = useLocation();
  const navigate = useNavigate();
  const {
    datasetMode,
    lastHouseholdId,
    lastEpmRoute,
    setLastEpmRoute,
    sidebarCollapsed,
    setSidebarCollapsed,
  } = useAppState();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const drawerDialogRef = useRef<HTMLDialogElement>(null);
  const drawerSheetRef = useRef<HTMLDivElement>(null);

  const isHouseholdMode = location.pathname.startsWith("/hogar");

  useEffect(() => {
    if (location.pathname.startsWith("/epm")) {
      setLastEpmRoute(`${location.pathname}${location.search}`);
    }
  }, [location.pathname, location.search, setLastEpmRoute]);

  useEffect(() => {
    setMobileMenuOpen(false);
  }, [location.pathname]);

  useEffect(() => {
    const dialog = drawerDialogRef.current;
    if (!dialog) return;

    if (mobileMenuOpen) {
      if (!dialog.open) {
        dialog.showModal();
      }
    } else if (dialog.open) {
      dialog.close();
    }
  }, [mobileMenuOpen]);

  const handleSwitchMode = (target: "epm" | "hogar") => {
    if (target === "epm" && isHouseholdMode) {
      navigate(lastEpmRoute || "/epm", { viewTransition: true });
    } else if (target === "hogar" && !isHouseholdMode) {
      navigate(`/hogar/${lastHouseholdId || "HH_0001"}`, { viewTransition: true });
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
          viewTransition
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
                <li key={to}>
                  <NavLink
                    to={to}
                    end={end}
                    viewTransition
                    aria-label={collapsed ? label : undefined}
                    className={({ isActive }) =>
                      `flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium transition-colors duration-150 ${
                        collapsed ? "justify-center px-2" : ""
                      } ${
                        isActive
                          ? "bg-epm-deep text-white shadow-xs"
                          : "text-ink-muted hover:text-ink hover:bg-subtle"
                      }`
                    }
                  >
                    <Icon className="size-[18px] shrink-0" strokeWidth={1.9} aria-hidden="true" />
                    {!collapsed && <span className="truncate">{label}</span>}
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
              <NavLink
                to={`/hogar/${lastHouseholdId}`}
                aria-label={collapsed ? `Ficha ${lastHouseholdId}` : undefined}
                className={`flex items-center gap-3 rounded-xl px-3 py-2.5 text-sm font-medium bg-epm-deep text-white ${
                  collapsed ? "justify-center px-2" : ""
                }`}
              >
                <Home className="size-[18px] shrink-0" strokeWidth={1.9} aria-hidden="true" />
                {!collapsed && (
                  <span className="truncate tabular-nums">Ficha {lastHouseholdId}</span>
                )}
              </NavLink>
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
          viewTransition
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
        {/* Desktop Collapsible Sidebar (viewport-matched even when DemoBanner is shown) */}
        <aside
          className={`epm-vt-sidebar no-print hidden lg:flex flex-col shrink-0 bg-surface border-e border-border-epm transition-[width] duration-200 ease-[var(--ease-drawer)] ${
            sidebarCollapsed ? "w-[72px]" : "w-[256px]"
          }`}
        >
          <div
            className={`sticky top-0 flex flex-col min-h-0 ${
              datasetMode === "synthetic_demo" ? "h-[calc(100dvh-33px)]" : "h-dvh"
            }`}
          >
            {renderNavContent(sidebarCollapsed)}
          </div>
        </aside>

        {/* Native Top-Layer Mobile Navigation Drawer */}
        <dialog
          ref={drawerDialogRef}
          id="mobile-nav-drawer"
          aria-label="Menú principal"
          onClose={() => setMobileMenuOpen(false)}
          onClick={(event) => {
            if (drawerSheetRef.current && !drawerSheetRef.current.contains(event.target as Node)) {
              setMobileMenuOpen(false);
            }
          }}
          className="epm-drawer no-print lg:hidden"
        >
          <div
            ref={drawerSheetRef}
            className="relative w-[272px] max-w-[82vw] h-svh bg-surface border-e border-border-epm shadow-[var(--shadow-elevated)] flex flex-col"
          >
            <button
              type="button"
              onClick={() => setMobileMenuOpen(false)}
              aria-label="Cerrar menú"
              className="absolute top-3.5 end-3.5 size-9 rounded-full flex items-center justify-center text-ink-muted hover:text-ink hover:bg-subtle"
            >
              <X className="size-4" strokeWidth={2} aria-hidden="true" />
            </button>
            {renderNavContent(false, true)}
          </div>
        </dialog>

        {/* Main Workspace Column */}
        <div className="flex-1 flex flex-col min-w-0">
          <header className="epm-vt-topbar no-print sticky top-0 z-30 h-14 bg-surface/95 backdrop-blur-xs border-b border-border-epm px-4 sm:px-6 lg:px-8 flex items-center justify-between gap-4">
            <div className="flex items-center gap-3 min-w-0">
              <button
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
                  className={`inline-flex items-center gap-1.5 rounded-full px-3 sm:px-3.5 py-1.5 text-xs font-semibold transition-[background-color,color,transform] duration-150 ease-out active:scale-[0.96] ${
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
