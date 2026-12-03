import { useEffect, useState } from "react";
import { AlertCircle, Download, Printer, Scale } from "lucide-react";
import { isRouteErrorResponse, Link, useNavigate } from "react-router";
import { AppShell } from "~/components/AppShell";
import { BrandLogo } from "~/components/BrandLogo";
import { ConceptHintButton, SectionGlossaryTrigger } from "~/components/ConceptGlossary";
import { HouseholdCombobox } from "~/components/HouseholdCombobox";
import { SectionTabs, type SectionTabItem } from "~/components/SectionTabs";
import type { GlossarySectionId } from "~/lib/glossary";
import { EndUsesTwoLayersCard } from "~/components/household/EndUsesTwoLayersCard";
import { EpmAdvisoryCard } from "~/components/household/EpmAdvisoryCard";
import { HourlyCurveChart } from "~/components/household/HourlyCurveChart";
import { IceSummaryCard } from "~/components/household/IceSummaryCard";
import { LocalExplainerPanel } from "~/components/household/LocalExplainerPanel";
import { PaymentHealthCard } from "~/components/household/PaymentHealthCard";
import { ReliefPlanSimulator } from "~/components/household/ReliefPlanSimulator";
import { useAppState } from "~/context/AppStateContext";
import {
  ApiError,
  apiClient,
  type HouseholdDetailResponse,
  type HouseholdExplainResponse,
  type HouseholdSimulationResponse,
  type QuestionKey,
} from "~/lib/api/client";
import { formatCop, formatDec1, formatDec2 } from "~/lib/format";
import { exportHouseholdPdf } from "~/lib/print";
import type { Route } from "./+types/hogar.$id";

const CREG_BAND_META: Record<
  string,
  { badgeText: string; badgeClass: string; boxClass: string }
> = {
  baja_ocupacion: {
    badgeText: "Banda <20% · Baja ocupación / posible corte",
    badgeClass: "bg-canvas text-ink-muted border-border-epm",
    boxClass: "border-border-epm bg-canvas/60",
  },
  credito_lt_90: {
    badgeText: "Banda <90% · Zona de incentivo",
    badgeClass: "bg-epm-tint text-epm-deep border-[#CBE5D6]",
    boxClass: "border-[#CBE5D6] bg-epm-tint/40",
  },
  incentivo_lt_90: {
    badgeText: "Banda <90% · Zona de incentivo",
    badgeClass: "bg-epm-tint text-epm-deep border-[#CBE5D6]",
    boxClass: "border-[#CBE5D6] bg-epm-tint/40",
  },
  neutral_90_110: {
    badgeText: "Banda 90–110% · Dentro de meta",
    badgeClass: "bg-canvas text-ink border-border-epm",
    boxClass: "border-border-epm bg-surface",
  },
  recargo_gt_110: {
    badgeText: "Banda >110% · Riesgo de recargo",
    badgeClass: "bg-risk-medium-bg text-risk-medium border-risk-medium-border",
    boxClass: "border-risk-medium-border bg-risk-medium-bg/55",
  },
};

export async function clientLoader({ params, request }: Route.ClientLoaderArgs) {
  const id = params.id || "HH_0001";
  try {
    return await apiClient.getHouseholdDetail(id, request.signal);
  } catch (err) {
    if (err instanceof ApiError && err.status === 404) {
      throw new Response(err.detail, { status: 404 });
    }
    throw err;
  }
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const { dataStatus } = useAppState();
  const fallbackHouseholdId = dataStatus?.default_household_id || "HH_0001";
  let title = "No se pudo cargar la ficha del hogar";
  let message = "Ocurrió un error al consultar la API local de EnergiQ.";

  if (isRouteErrorResponse(error)) {
    title = error.status === 404 ? "Hogar no encontrado (404)" : `Error ${error.status}`;
    message = typeof error.data === "string" && error.data ? error.data : message;
  } else if (error instanceof Error) {
    message = error.message;
  }

  return (
    <AppShell title={title} subtitle="Verificación de identificador residencial en EnergiQ">
      <div
        role="alert"
        className="rounded-2xl border border-risk-high-border bg-surface p-6 max-w-xl space-y-4 shadow-[var(--shadow-card)]"
      >
        <div className="flex items-start gap-3">
          <AlertCircle className="size-5 text-risk-high shrink-0 mt-0.5" aria-hidden="true" />
          <div className="space-y-1">
            <h2 className="text-base font-bold text-ink">{title}</h2>
            <p className="text-sm text-ink-muted">{message}</p>
          </div>
        </div>
        <div className="flex flex-wrap gap-3">
          <Link
            to="/epm/clientes"
            className="inline-flex items-center px-4 py-2 rounded-full bg-epm-primary text-white text-xs font-semibold hover:bg-epm-deep transition-colors"
          >
            Volver a Cartera Prioritaria
          </Link>
          <Link
            to={`/hogar/${encodeURIComponent(fallbackHouseholdId)}`}
            className="inline-flex items-center px-4 py-2 rounded-full border border-border-epm bg-canvas text-xs font-semibold text-ink hover:bg-subtle transition-colors"
          >
            {`Ir al hogar ${fallbackHouseholdId}`}
          </Link>
        </div>
      </div>
    </AppShell>
  );
}

interface HouseholdWorkspaceProps {
  household: HouseholdDetailResponse;
}

/** Keyed per household_id so offer selection resets on mount with zero stale double-fetch. */
function HouseholdInteractiveWorkspace({ household }: HouseholdWorkspaceProps) {
  const [selectedOfferIds, setSelectedOfferIds] = useState<string[]>(() =>
    household.recommendations.slice(0, 2).map((r) => r.offer_id),
  );
  const [simResult, setSimResult] = useState<HouseholdSimulationResponse | null>(null);
  const [activeChip, setActiveChip] = useState<QuestionKey>("why_ice");
  const [explainResult, setExplainResult] = useState<HouseholdExplainResponse | null>(null);

  useEffect(() => {
    const controller = new AbortController();
    apiClient
      .simulateHousehold(
        household.household_id,
        { selected_offer_ids: selectedOfferIds },
        controller.signal,
      )
      .then((res) => setSimResult(res))
      .catch(() => {
        if (!controller.signal.aborted) setSimResult(null);
      });
    return () => controller.abort();
  }, [household.household_id, selectedOfferIds]);

  useEffect(() => {
    const controller = new AbortController();
    apiClient
      .explainHousehold(
        household.household_id,
        { question_key: activeChip, selected_offer_ids: selectedOfferIds },
        controller.signal,
      )
      .then((res) => setExplainResult(res))
      .catch(() => {
        if (!controller.signal.aborted) setExplainResult(null);
      });
    return () => controller.abort();
  }, [household.household_id, activeChip, selectedOfferIds]);

  const toggleOffer = (offerId: string) => {
    setSelectedOfferIds((prev) =>
      prev.includes(offerId) ? prev.filter((id) => id !== offerId) : [...prev, offerId],
    );
  };

  return (
    <div className="grid lg:grid-cols-12 gap-5 print:gap-2 items-stretch">
      <ReliefPlanSimulator
        household={household}
        selectedOfferIds={selectedOfferIds}
        simResult={simResult}
        onToggleOffer={toggleOffer}
      />
      <div className="lg:col-span-5 flex flex-col gap-5 print:gap-2">
        <LocalExplainerPanel
          activeChip={activeChip}
          onSelectChip={setActiveChip}
          explainResult={explainResult}
        />
        <EpmAdvisoryCard
          household={household}
          selectedOfferIds={selectedOfferIds}
          simResult={simResult}
        />
      </div>
    </div>
  );
}

const ANCHOR_TO_TAB: Record<string, string> = {
  "#curva-24h": "curva",
  "#usos-finales": "usos",
  "#simulador-acciones": "alivio",
  "#explicador-local": "alivio",
};

export default function HouseholdDetailRoute({ loaderData }: Route.ComponentProps) {
  const household = loaderData;
  const navigate = useNavigate();
  const { setLastHouseholdId } = useAppState();
  const [activeTab, setActiveTab] = useState<string>("curva");

  useEffect(() => {
    setLastHouseholdId(household.household_id);
  }, [household.household_id, setLastHouseholdId]);

  useEffect(() => {
    const activateFromHash = (hash: string) => {
      const targetTab = ANCHOR_TO_TAB[hash];
      if (targetTab) {
        setActiveTab(targetTab);
      }
    };

    if (window.location.hash) {
      activateFromHash(window.location.hash);
    }

    const onHashChange = () => activateFromHash(window.location.hash);

    window.addEventListener("hashchange", onHashChange);
    return () => {
      window.removeEventListener("hashchange", onHashChange);
    };
  }, []);

  const handleDownloadJson = () => {
    const payload = {
      metadata: {
        plataforma: "EnergiQ — Del Medidor a la Acción (Grupo EPM)",
        dataset_mode: household.dataset_mode,
        regla_riesgo_tarifario: "Indicador independiente del ICE",
      },
      hogar: {
        id: household.household_id,
        segmento: household.segment_label,
        grupo_par: household.peer_group,
        cobertura: household.coverage_status,
        consumo_mensual_kwh: household.monthly_kwh,
      },
      ice: {
        puntaje_total: household.ice_score,
        subindices: household.subindices,
      },
      pico_personal_24h: {
        hora: household.personal_peak_hour ?? null,
        potencia_kw: household.personal_peak_kw ?? null,
        regimen: household.peak_regime ?? null,
      },
      meta_creg_101_120: household.creg_101_120 ?? null,
      riesgo_tarifario_separado: household.tariff_risk,
      usos_finales: household.end_uses,
      recomendaciones: household.recommendations,
      curva_horaria_24h: household.hourly_curve,
    };
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `energiq_ficha_${household.household_id}.json`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const creg = household.creg_101_120 ?? null;
  const cregMeta = creg
    ? (CREG_BAND_META[creg.band] ?? CREG_BAND_META.neutral_90_110)
    : null;
  const effectiveTariff =
    household.monthly_kwh > 0 && household.tariff_risk.current_bill_cop > 0
      ? household.tariff_risk.current_bill_cop / household.monthly_kwh
      : 770;
  const estSurchargeCop =
    creg && creg.band === "recargo_gt_110" && creg.excess_kwh_month > 0
      ? creg.excess_kwh_month * Math.max(0, creg.surcharge_factor - 1) * effectiveTariff
      : 0;

  return (
    <AppShell
      title={`Ficha del Hogar ${household.household_id}`}
      subtitle={`${household.segment_label} · Cobertura ${household.coverage_status === "sufficient" ? "suficiente" : "insuficiente"}`}
      headerActions={
        <div className="flex flex-wrap items-center justify-between gap-3">
          <HouseholdCombobox
            currentId={household.household_id}
            onSelect={(nextId) =>
              navigate(`/hogar/${encodeURIComponent(nextId)}`, { viewTransition: true })
            }
          />

          <div className="flex flex-wrap items-center gap-2">
            <SectionGlossaryTrigger sectionId="hogar_resumen" />
            <button
              type="button"
              onClick={() => exportHouseholdPdf(household.household_id)}
              className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-full border border-border-epm bg-surface text-xs font-semibold text-ink hover:bg-subtle transition-[transform,background-color] duration-150 active:scale-[0.96]"
            >
              <Printer className="size-3.5" strokeWidth={1.9} aria-hidden="true" />
              <span>Imprimir / Guardar PDF</span>
            </button>
            <button
              type="button"
              onClick={handleDownloadJson}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-full bg-epm-primary text-white text-xs font-semibold hover:bg-epm-deep transition-[transform,background-color] duration-150 active:scale-[0.96]"
            >
              <Download className="size-3.5" strokeWidth={2} aria-hidden="true" />
              <span>Descargar JSON</span>
            </button>
          </div>
        </div>
      }
    >
      <div className="print-only border-b border-border-epm pb-2.5 mb-3">
        <div className="flex items-center justify-between gap-4">
          <div className="min-w-0">
            <BrandLogo size="sm" className="mb-1" />
            <h1 className="text-xl font-bold text-ink">
              Ficha Energética del Hogar {household.household_id}
            </h1>
            <p className="text-xs text-ink-muted">{household.segment_label}</p>
          </div>
          <p className="text-[11px] text-ink-muted text-end shrink-0">
            {household.dataset_mode === "synthetic_demo"
              ? "Modo demostración con datos sintéticos"
              : "Datos reales EPM"}
          </p>
        </div>
      </div>

      <section
        id="resumen-ice"
        className="grid lg:grid-cols-12 gap-5 print:gap-3 items-stretch print-break-avoid"
      >
        <IceSummaryCard household={household} />
        <PaymentHealthCard tariffRisk={household.tariff_risk} />
      </section>

      {creg && cregMeta && (
        <section
          id="meta-creg-101-120"
          aria-labelledby="creg-goal-heading"
          className={`rounded-2xl border p-4 sm:p-5 print:p-3.5 shadow-[var(--shadow-card)] space-y-3 print:space-y-2 print-break-avoid ${cregMeta.boxClass}`}
        >
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-start gap-2.5 min-w-0">
              <Scale className="size-4 text-epm-deep shrink-0 mt-0.5" aria-hidden="true" />
              <div className="min-w-0">
                <div className="flex items-center gap-2">
                  <h2 id="creg-goal-heading" className="text-sm sm:text-base font-bold text-ink">
                    Meta CREG 101 120 (2026) — Seguimiento individual de meta y banda
                  </h2>
                  <ConceptHintButton conceptId="creg_101_120" sectionId="hogar_resumen" />
                </div>
                <p className="text-xs text-ink-muted mt-0.5">
                  Comparación de consumo reciente frente a la meta diaria del hogar. Exento de
                  recargo si opera en modalidad PREPAGO (CREG 101 120/126/142).
                </p>
              </div>
            </div>
            <span
              className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold shrink-0 ${cregMeta.badgeClass}`}
            >
              {cregMeta.badgeText}
            </span>
          </div>

          <dl className="grid sm:grid-cols-2 lg:grid-cols-4 print:grid-cols-4 gap-3 print:gap-2 text-xs tabular-nums">
            <div className="rounded-xl border border-border-epm bg-surface px-3.5 py-2.5">
              <dt className="text-ink-muted">Meta diaria 12m</dt>
              <dd className="mt-0.5 text-sm font-bold text-ink">
                {formatDec2(creg.meta_daily_kwh)} kWh/día
              </dd>
            </div>
            <div className="rounded-xl border border-border-epm bg-surface px-3.5 py-2.5">
              <dt className="text-ink-muted">Consumo diario reciente</dt>
              <dd className="mt-0.5 text-sm font-bold text-ink">
                {formatDec2(creg.recent_daily_kwh)} kWh/día ({formatDec1(creg.ratio_pct)}%)
              </dd>
            </div>
            <div className="rounded-xl border border-border-epm bg-surface px-3.5 py-2.5">
              <dt className="text-ink-muted">Excedente mensual sobre meta</dt>
              <dd className="mt-0.5 text-sm font-bold text-ink">
                {formatDec1(creg.excess_kwh_month)} kWh/mes
              </dd>
            </div>
            <div className="rounded-xl border border-border-epm bg-surface px-3.5 py-2.5">
              <dt className="text-ink-muted">Recargo estimado CREG / mes</dt>
              <dd
                className={`mt-0.5 text-sm font-bold ${
                  estSurchargeCop > 0 ? "text-risk-high" : "text-epm-deep"
                }`}
              >
                {estSurchargeCop > 0 ? `${formatCop(estSurchargeCop)}/mes` : "$ 0 (sin recargo)"}
              </dd>
            </div>
          </dl>
        </section>
      )}

      <SectionTabs
        ariaLabel="Secciones de la ficha del hogar"
        activeTabId={activeTab}
        onChange={setActiveTab}
        headerRight={
          <SectionGlossaryTrigger
            sectionId={
              (activeTab === "usos"
                ? "hogar_usos"
                : activeTab === "alivio"
                  ? "hogar_alivio"
                  : "hogar_curva") satisfies GlossarySectionId
            }
          />
        }
        tabs={
          [
            {
              id: "curva",
              label: "Curva y Anomalías 24h",
              badge:
                (household.anomaly_total_count ?? household.anomalies.length) > 0
                  ? String(household.anomaly_total_count ?? household.anomalies.length)
                  : undefined,
              printTitle: "Curva horaria 24h y anomalías",
              content: <HourlyCurveChart household={household} />,
            },
            {
              id: "usos",
              label: "Usos Finales (2 Capas)",
              printTitle: "Desagregación de usos finales",
              content: (
                <EndUsesTwoLayersCard
                  endUses={household.end_uses}
                  recommendations={household.recommendations}
                  onJumpToRelief={() => setActiveTab("alivio")}
                />
              ),
            },
            {
              id: "alivio",
              label: "Plan de Alivio y Explicador",
              badge:
                household.recommendations.length > 0
                  ? `${household.recommendations.length} acc.`
                  : undefined,
              printTitle: "Plan de alivio mensual y explicación local",
              content: (
                <HouseholdInteractiveWorkspace
                  key={household.household_id}
                  household={household}
                />
              ),
            },
          ] satisfies SectionTabItem[]
        }
      />
    </AppShell>
  );
}
