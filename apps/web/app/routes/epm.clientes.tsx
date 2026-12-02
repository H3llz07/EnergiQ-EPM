import { useCallback, useEffect, useMemo, useState } from "react";
import { ArrowRight, ChevronLeft, ChevronRight, RotateCcw, Search } from "lucide-react";
import { Link, useNavigation, useSearchParams } from "react-router";
import { AppShell } from "~/components/AppShell";
import { RiskBadge } from "~/components/RiskBadge";
import { getSegmentVisual, SEGMENT_ORDER, SEGMENT_VISUALS } from "~/config/segments";
import {
  apiClient,
  type HouseholdListResponse,
  type HouseholdsQueryParams,
  type RiskLevel,
} from "~/lib/api/client";
import { getIceColor } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatInt } from "~/lib/format";
import type { Route } from "./+types/epm.clientes";

const PAGE_SIZE = 20;

type SortColumn = NonNullable<HouseholdsQueryParams["sort_by"]>;
type SortDir = NonNullable<HouseholdsQueryParams["sort_dir"]>;
type SortOptionValue =
  | "ice_score:asc"
  | "ice_score:desc"
  | "potential_saving_cop:desc"
  | "tariff_risk_score:desc"
  | "household_id:asc";

const VALID_SORT_OPTIONS: readonly SortOptionValue[] = [
  "ice_score:asc",
  "ice_score:desc",
  "potential_saving_cop:desc",
  "tariff_risk_score:desc",
  "household_id:asc",
];

const VALID_SORT_COLS: readonly SortColumn[] = [
  "ice_score",
  "tariff_risk_score",
  "monthly_kwh",
  "potential_saving_cop",
  "potential_saving_kwh",
  "household_id",
];

function parseOptionalNumber(raw: string | null): number | undefined {
  if (raw === null || raw.trim() === "") return undefined;
  const parsed = Number(raw);
  return Number.isFinite(parsed) && parsed >= 0 && parsed <= 100 ? parsed : undefined;
}

function parseRiskLevel(raw: string | null): RiskLevel | "" {
  return raw === "bajo" || raw === "medio" || raw === "alto" ? raw : "";
}

function parsePage(raw: string | null): number {
  const parsed = Number(raw);
  return Number.isInteger(parsed) && parsed >= 1 ? parsed : 1;
}

function parseSortBy(raw: string | null): SortColumn {
  return VALID_SORT_COLS.includes(raw as SortColumn) ? (raw as SortColumn) : "ice_score";
}

function icePresetFromBounds(minIce?: number, maxIce?: number): string {
  if (minIce === undefined && maxIce === undefined) return "all";
  if (minIce === 0 && maxIce === 49) return "0-49";
  if (minIce === 50 && maxIce === 74) return "50-74";
  if (minIce === 75 && maxIce === 100) return "75-100";
  return "custom";
}

export async function clientLoader({
  request,
}: Route.ClientLoaderArgs): Promise<HouseholdListResponse> {
  const sp = new URL(request.url).searchParams;
  const search = sp.get("search") ?? "";
  const segment = sp.get("segment") ?? sp.get("segmento") ?? "";
  const riskLevel = parseRiskLevel(sp.get("risk_level") ?? sp.get("riesgo"));
  const minIce = parseOptionalNumber(sp.get("min_ice"));
  const maxIce = parseOptionalNumber(sp.get("max_ice"));
  const sortBy = parseSortBy(sp.get("sort_by"));
  const sortDir: SortDir = sp.get("sort_dir") === "desc" ? "desc" : "asc";
  const page = parsePage(sp.get("page"));

  return apiClient.getPortfolioHouseholds(
    {
      segment: segment || undefined,
      risk_level: riskLevel || undefined,
      min_ice: minIce,
      max_ice: maxIce,
      search: search || undefined,
      sort_by: sortBy,
      sort_dir: sortDir,
      page,
      page_size: PAGE_SIZE,
    },
    request.signal,
  );
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const message =
    error instanceof Error ? error.message : "No fue posible consultar la cartera de clientes.";
  return (
    <AppShell
      title="Cartera Prioritaria de Hogares"
      subtitle="Priorización operativa por desempeño ICE y acompañamiento preventivo por Riesgo Tarifario separado"
    >
      <div role="alert" className="rounded-2xl border border-risk-high-border bg-risk-high-bg p-6 space-y-2">
        <p className="text-base font-bold text-risk-high">
          No fue posible cargar la cartera prioritaria
        </p>
        <p className="text-sm text-ink-muted">{message}</p>
      </div>
    </AppShell>
  );
}

export default function EpmClientesRoute({ loaderData }: Route.ComponentProps) {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigation = useNavigation();
  const isFetching = navigation.state === "loading";
  const data = loaderData;

  const search = searchParams.get("search") ?? "";
  const segment = searchParams.get("segment") ?? searchParams.get("segmento") ?? "";
  const riskLevel = parseRiskLevel(searchParams.get("risk_level") ?? searchParams.get("riesgo"));
  const minIce = parseOptionalNumber(searchParams.get("min_ice"));
  const maxIce = parseOptionalNumber(searchParams.get("max_ice"));
  const sortBy = parseSortBy(searchParams.get("sort_by"));
  const sortDir: SortDir = searchParams.get("sort_dir") === "desc" ? "desc" : "asc";
  const page = parsePage(searchParams.get("page"));

  const [searchInput, setSearchInput] = useState(search);

  useEffect(() => {
    setSearchInput(search);
  }, [search]);

  const updateParams = useCallback(
    (
      updates: Record<string, string | number | undefined | null>,
      resetPage = true,
      replaceHistory = false,
    ) => {
      setSearchParams(
        (prev) => {
          const next = new URLSearchParams(prev);
          next.delete("segmento");
          next.delete("riesgo");
          next.delete("ice");

          for (const [key, val] of Object.entries(updates)) {
            if (val === undefined || val === null || val === "") {
              next.delete(key);
            } else {
              next.set(key, String(val));
            }
          }
          if (resetPage) {
            next.delete("page");
          }
          return next;
        },
        { replace: replaceHistory },
      );
    },
    [setSearchParams],
  );

  useEffect(() => {
    const trimmed = searchInput.trim();
    if (trimmed === search) return;
    const handle = window.setTimeout(() => {
      updateParams({ search: trimmed || undefined }, true, true);
    }, 250);
    return () => window.clearTimeout(handle);
  }, [searchInput, search, updateParams]);

  const sortCombined = useMemo<SortOptionValue>(() => {
    const candidate = `${sortBy}:${sortDir}` as SortOptionValue;
    return VALID_SORT_OPTIONS.includes(candidate) ? candidate : "ice_score:asc";
  }, [sortBy, sortDir]);

  const icePreset = icePresetFromBounds(minIce, maxIce);
  const total = data.total;
  const totalPages = Math.max(1, Math.ceil(total / PAGE_SIZE));
  const rows = data.items;

  const hasActiveFilters =
    search !== "" ||
    segment !== "" ||
    riskLevel !== "" ||
    minIce !== undefined ||
    maxIce !== undefined;

  const clearFilters = () => {
    setSearchInput("");
    setSearchParams({});
  };

  const handleIcePresetChange = (value: string) => {
    if (value === "0-49") {
      updateParams({ min_ice: 0, max_ice: 49 });
    } else if (value === "50-74") {
      updateParams({ min_ice: 50, max_ice: 74 });
    } else if (value === "75-100") {
      updateParams({ min_ice: 75, max_ice: 100 });
    } else {
      updateParams({ min_ice: undefined, max_ice: undefined });
    }
  };

  return (
    <AppShell
      title="Cartera Prioritaria de Hogares"
      subtitle="Priorización operativa por desempeño ICE y acompañamiento preventivo por Riesgo Tarifario separado"
    >
      <section
        aria-label="Filtros de cartera"
        className="rounded-2xl border border-border-epm bg-surface p-4 sm:p-5 space-y-4 shadow-[var(--shadow-card)]"
      >
        <div className="grid sm:grid-cols-2 lg:grid-cols-12 gap-3 items-end">
          <div className="lg:col-span-3 space-y-1">
            <label htmlFor="client-search" className="block text-xs font-semibold text-ink-muted">
              Buscar hogar (ID o segmento)
            </label>
            <div className="relative">
              <Search
                className="size-4 text-ink-muted absolute start-3 top-1/2 -translate-y-1/2 pointer-events-none"
                aria-hidden="true"
              />
              <input
                id="client-search"
                type="search"
                value={searchInput}
                onChange={(e) => setSearchInput(e.target.value)}
                placeholder="Ej. HH_0001 o Pico nocturno"
                className="w-full ps-9 pe-3 py-2 rounded-xl border border-border-epm bg-canvas text-base sm:text-sm text-ink placeholder:text-ink-muted focus:bg-surface"
              />
            </div>
          </div>

          <div className="lg:col-span-3 space-y-1">
            <label htmlFor="filter-segment" className="block text-xs font-semibold text-ink-muted">
              Segmento energético
            </label>
            <select
              id="filter-segment"
              value={segment}
              onChange={(e) => updateParams({ segment: e.target.value || undefined })}
              className="w-full px-3 py-2 rounded-xl border border-border-epm bg-canvas text-base sm:text-sm text-ink focus:bg-surface"
            >
              <option value="">Todos los segmentos</option>
              {SEGMENT_ORDER.map((id) => (
                <option key={id} value={id}>
                  {SEGMENT_VISUALS[id].label}
                </option>
              ))}
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1">
            <label htmlFor="filter-ice" className="block text-xs font-semibold text-ink-muted">
              Rango ICE
            </label>
            <select
              id="filter-ice"
              value={icePreset}
              onChange={(e) => handleIcePresetChange(e.target.value)}
              className="w-full px-3 py-2 rounded-xl border border-border-epm bg-canvas text-base sm:text-sm text-ink focus:bg-surface"
            >
              <option value="all">Todos (0–100)</option>
              <option value="0-49">Prioridad (&lt; 50)</option>
              <option value="50-74">Moderado (50–74)</option>
              <option value="75-100">Eficiente (&ge; 75)</option>
              {icePreset === "custom" && (
                <option value="custom">
                  Rango {minIce ?? 0}–{maxIce ?? 100}
                </option>
              )}
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1">
            <label htmlFor="filter-risk" className="block text-xs font-semibold text-ink-muted">
              Riesgo tarifario
            </label>
            <select
              id="filter-risk"
              value={riskLevel}
              onChange={(e) => updateParams({ risk_level: e.target.value || undefined })}
              className="w-full px-3 py-2 rounded-xl border border-border-epm bg-canvas text-base sm:text-sm text-ink focus:bg-surface"
            >
              <option value="">Todos los niveles</option>
              <option value="alto">Alto</option>
              <option value="medio">Medio</option>
              <option value="bajo">Bajo</option>
            </select>
          </div>

          <div className="lg:col-span-2 space-y-1">
            <label htmlFor="sort-clients" className="block text-xs font-semibold text-ink-muted">
              Ordenar por
            </label>
            <select
              id="sort-clients"
              value={sortCombined}
              onChange={(e) => {
                const [col, dir] = e.target.value.split(":");
                updateParams({ sort_by: col, sort_dir: dir });
              }}
              className="w-full px-3 py-2 rounded-xl border border-border-epm bg-canvas text-base sm:text-sm text-ink focus:bg-surface"
            >
              <option value="ice_score:asc">Menor ICE primero</option>
              <option value="ice_score:desc">Mayor ICE primero</option>
              <option value="potential_saving_cop:desc">Mayor ahorro COP</option>
              <option value="tariff_risk_score:desc">Riesgo tarifario alto</option>
              <option value="household_id:asc">ID Hogar (A–Z)</option>
            </select>
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-border-epm text-xs text-ink-muted">
          <p className="tabular-nums">
            {isFetching ? (
              "Actualizando resultados…"
            ) : (
              <>
                Coincidencias encontradas: <strong className="text-ink">{formatInt(total)}</strong>{" "}
                hogares
              </>
            )}
          </p>
          {hasActiveFilters && (
            <button
              type="button"
              onClick={clearFilters}
              className="inline-flex items-center gap-1.5 font-semibold text-epm-primary hover:text-epm-deep"
            >
              <RotateCcw className="size-3.5" aria-hidden="true" />
              <span>Limpiar filtros</span>
            </button>
          )}
        </div>
      </section>

      <section
        className={`rounded-2xl border border-border-epm bg-surface shadow-[var(--shadow-card)] overflow-hidden transition-opacity duration-150 ${
          isFetching ? "opacity-60" : "opacity-100"
        }`}
      >
        {rows.length === 0 ? (
          <div className="p-12 text-center space-y-3">
            <p className="text-base font-bold text-ink">
              No encontramos hogares con los filtros seleccionados
            </p>
            <p className="text-sm text-ink-muted max-w-md mx-auto">
              Ajusta el rango de ICE, el segmento, la búsqueda o el nivel de riesgo tarifario para
              ver resultados.
            </p>
            {hasActiveFilters && (
              <button
                type="button"
                onClick={clearFilters}
                className="mt-2 inline-flex items-center gap-2 px-4 py-2 rounded-full bg-epm-primary text-white text-xs font-semibold hover:bg-epm-deep transition-colors"
              >
                <RotateCcw className="size-3.5" aria-hidden="true" />
                <span>Limpiar filtros</span>
              </button>
            )}
          </div>
        ) : (
          <>
            <div
              tabIndex={0}
              role="region"
              aria-label="Tabla de hogares priorizados"
              className="overflow-x-auto"
            >
              <table className="epm-table-clean w-full text-start border-collapse">
                <caption className="visually-hidden">
                  Listado paginado de hogares con puntaje ICE, riesgo tarifario y potencial de
                  ahorro mensual
                </caption>
                <thead>
                  <tr className="bg-subtle/80 border-b border-border-epm text-xs font-semibold text-ink-muted">
                    <th scope="col" className="py-2.5 ps-4 pe-2.5 text-start">
                      ID Hogar
                    </th>
                    <th scope="col" className="py-2.5 px-2.5 text-start">
                      Segmento
                    </th>
                    <th scope="col" className="py-2.5 px-2.5 text-start">
                      ICE (0–100)
                    </th>
                    <th scope="col" className="py-2.5 px-2.5 text-start">
                      Riesgo Tarifario
                    </th>
                    <th scope="col" className="py-2.5 px-2.5 text-end">
                      Consumo
                    </th>
                    <th scope="col" className="py-2.5 px-2.5 text-end">
                      Ahorro potencial
                    </th>
                    <th scope="col" className="py-2.5 ps-2.5 pe-4 text-end">
                      Acción
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-border-epm text-sm">
                  {rows.map((h) => {
                    const segMeta = getSegmentVisual(h.segment, h.segment_label);
                    const iceVal = h.ice_score ?? null;
                    return (
                      <tr
                        key={h.household_id}
                        className="hover:bg-canvas/80 transition-colors duration-100"
                      >
                        <td className="py-2.5 ps-4 pe-2.5 whitespace-nowrap">
                          <div className="font-bold text-ink tabular-nums">{h.household_id}</div>
                          <div className="text-[11px] text-ink-muted">
                            {h.coverage_status === "sufficient" ? "AMI suficiente" : "Insuficiente"}
                          </div>
                        </td>

                        <td className="py-2.5 px-2.5 whitespace-nowrap">
                          <span
                            className="inline-flex items-center gap-1.5 rounded-full px-2.5 py-0.5 text-xs font-semibold max-w-[170px]"
                            style={{
                              backgroundColor: segMeta.badgeBg,
                              color: segMeta.badgeText,
                            }}
                          >
                            <span
                              className="size-1.5 rounded-full shrink-0"
                              style={{ backgroundColor: segMeta.color }}
                              aria-hidden="true"
                            />
                            <span className="truncate">{h.segment_label}</span>
                          </span>
                        </td>

                        <td className="py-2.5 px-2.5 whitespace-nowrap">
                          <div className="flex items-center gap-2">
                            <span className="font-bold text-ink tabular-nums w-9">
                              {formatDec1(iceVal)}
                            </span>
                            <div className="w-12 xl:w-16 h-2 rounded-full bg-border-epm overflow-hidden">
                              <div
                                className="h-full rounded-full"
                                style={{
                                  width: `${iceVal !== null ? Math.min(100, Math.max(0, iceVal)) : 0}%`,
                                  backgroundColor: getIceColor(iceVal),
                                }}
                              />
                            </div>
                          </div>
                        </td>

                        <td className="py-2.5 px-2.5 whitespace-nowrap">
                          <RiskBadge level={h.tariff_risk_level} compact />
                        </td>

                        <td className="py-2.5 px-2.5 text-end whitespace-nowrap tabular-nums text-ink">
                          {formatInt(h.monthly_kwh)} kWh
                        </td>

                        <td className="py-2.5 px-2.5 text-end whitespace-nowrap tabular-nums">
                          <div className="font-semibold text-epm-primary">
                            {formatCop(h.potential_saving_cop)}/mes
                          </div>
                          <div className="text-xs text-ink-muted">
                            {formatInt(h.potential_saving_kwh)} kWh/mes
                          </div>
                        </td>

                        <td className="py-2.5 ps-2.5 pe-4 text-end whitespace-nowrap">
                          <Link
                            to={`/hogar/${encodeURIComponent(h.household_id)}`}
                            className="inline-flex items-center gap-1.5 ps-3 pe-2.5 py-1.5 rounded-full border border-border-epm bg-surface text-xs font-semibold text-ink hover:border-epm-primary hover:text-epm-primary transition-[border-color,color,transform] duration-150 active:scale-[0.96]"
                          >
                            <span>Ver ficha</span>
                            <ArrowRight className="size-3.5" aria-hidden="true" />
                          </Link>
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>

            <div className="px-5 py-3.5 border-t border-border-epm bg-canvas/50 flex flex-wrap items-center justify-between gap-3 text-xs text-ink-muted">
              <span className="tabular-nums">
                Página <strong className="text-ink">{page}</strong> de{" "}
                <strong className="text-ink">{totalPages}</strong> · Total{" "}
                <strong className="text-ink">{formatInt(total)}</strong> hogares
              </span>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={page <= 1 || isFetching}
                  onClick={() => updateParams({ page: Math.max(1, page - 1) }, false)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full border border-border-epm bg-surface text-ink font-medium disabled:opacity-40 hover:bg-subtle transition-colors"
                >
                  <ChevronLeft className="size-3.5" aria-hidden="true" />
                  <span>Anterior</span>
                </button>
                <button
                  type="button"
                  disabled={page >= totalPages || isFetching}
                  onClick={() => updateParams({ page: Math.min(totalPages, page + 1) }, false)}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-full border border-border-epm bg-surface text-ink font-medium disabled:opacity-40 hover:bg-subtle transition-colors"
                >
                  <span>Siguiente</span>
                  <ChevronRight className="size-3.5" aria-hidden="true" />
                </button>
              </div>
            </div>
          </>
        )}
      </section>
    </AppShell>
  );
}
