import { useEffect, useState } from "react";
import { AlertCircle, Download, Printer } from "lucide-react";
import { isRouteErrorResponse, Link, useNavigate } from "react-router";
import { AppShell } from "~/components/AppShell";
import { HouseholdCombobox } from "~/components/HouseholdCombobox";
import { SectionTabs, type SectionTabItem } from "~/components/SectionTabs";
import { EndUsesTwoLayersCard } from "~/components/household/EndUsesTwoLayersCard";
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
import type { Route } from "./+types/hogar.$id";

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
    <div className="grid lg:grid-cols-12 gap-5 items-stretch">
      <ReliefPlanSimulator
        household={household}
        selectedOfferIds={selectedOfferIds}
        simResult={simResult}
        onToggleOffer={toggleOffer}
      />
      <LocalExplainerPanel
        activeChip={activeChip}
        onSelectChip={setActiveChip}
        explainResult={explainResult}
      />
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
    const onAnchorEvent = (event: Event) => {
      const custom = event as CustomEvent<{ href?: string }>;
      if (custom.detail?.href) {
        activateFromHash(custom.detail.href);
      }
    };

    window.addEventListener("hashchange", onHashChange);
    window.addEventListener("energiq:household-anchor", onAnchorEvent);
    return () => {
      window.removeEventListener("hashchange", onHashChange);
      window.removeEventListener("energiq:household-anchor", onAnchorEvent);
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
            <button
              type="button"
              onClick={() => window.print()}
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
      <div className="print-only border-b border-border-epm pb-3 mb-4">
        <div className="flex items-center justify-between">
          <div>
            <p className="text-xs font-semibold text-epm-deep">
              EnergiQ — Del Medidor a la Acción (EPM)
            </p>
            <h1 className="text-xl font-bold text-ink">
              Ficha Energética del Hogar {household.household_id}
            </h1>
            <p className="text-xs text-ink-muted">{household.segment_label}</p>
          </div>
          <p className="text-[11px] text-ink-muted text-end">
            {household.dataset_mode === "synthetic_demo"
              ? "Modo demostración con datos sintéticos"
              : "Datos reales EPM"}
          </p>
        </div>
      </div>

      <section id="resumen-ice" className="grid lg:grid-cols-12 gap-5 items-stretch print-break-avoid">
        <IceSummaryCard household={household} />
        <PaymentHealthCard tariffRisk={household.tariff_risk} />
      </section>

      <SectionTabs
        ariaLabel="Secciones de la ficha del hogar"
        activeTabId={activeTab}
        onChange={setActiveTab}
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
              content: <EndUsesTwoLayersCard endUses={household.end_uses} />,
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
