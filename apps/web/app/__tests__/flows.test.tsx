import { useState } from "react";
import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider, useRouteError } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { EnergyGridIntro } from "~/components/EnergyGridIntro";
import { HouseholdCombobox } from "~/components/HouseholdCombobox";
import { MotionProviders } from "~/components/MotionProviders";
import { SectionTabs } from "~/components/SectionTabs";
import { TechnicalGuideModal } from "~/components/TechnicalGuideModal";
import { AppStateProvider } from "~/context/AppStateContext";
import { EpmAdvisoryCard } from "~/components/household/EpmAdvisoryCard";
import { HourlyCurveChart, HourlyCurveTooltip } from "~/components/household/HourlyCurveChart";
import { exportHouseholdPdf } from "~/lib/print";
import { IceSummaryCard } from "~/components/household/IceSummaryCard";
import { LocalExplainerPanel } from "~/components/household/LocalExplainerPanel";
import {
  apiClient,
  type DataStatusResponse,
  type ElNinoSimulationResponse,
  type HouseholdDetailResponse,
  type HouseholdListResponse,
} from "~/lib/api/client";
import EpmAuditoriaRoute from "~/routes/epm.auditoria";
import EpmClientesRoute from "~/routes/epm.clientes";
import EpmElNinoRoute, { ElNinoCurveTooltip } from "~/routes/epm.el-nino";
import HouseholdDetailRoute, {
  ErrorBoundary as HouseholdErrorBoundary,
} from "~/routes/hogar.$id";

function mockDataStatus(): DataStatusResponse {
  return {
    dataset_mode: "synthetic_demo",
    total_households: 500,
    sufficient_households: 480,
    insufficient_households: 20,
    temporal_coverage_days: 60,
    active_subindices: ["curva_punta", "estabilidad", "carga_base", "calidad_electrica"],
    has_power_quality: true,
    has_notifications: true,
    active_k: 4,
    peer_stratification_used: true,
    sensitivity: [
      { scheme: "Base (Experto)", spearman_rho: 1.0, mean_rank_shift: 0.0, top_20_agreement: 1.0 },
      { scheme: "Pesos iguales", spearman_rho: 0.96, mean_rank_shift: 1.4, top_20_agreement: 0.9 },
    ],
    silhouette_rows: [
      { segment: "eficiente_estable", label: "Eficiente estable", count: 200, silhouette: 0.61 },
      { segment: "pico_nocturno", label: "Pico nocturno marcado", count: 280, silhouette: 0.54 },
    ],
    silhouette_sweep: { "k=3": 0.52, "k=4": 0.57, "k=5": 0.49 },
    payment_model: {
      supervised_model_used: true,
      model_name: "LogisticRegression + CalibratedSigmoid",
      model_mode: "prospective_lag",
      cv_folds: 5,
      positive_rate: 0.24,
      roc_auc: 0.892,
      pr_auc: 0.785,
      brier_score: 0.112,
      mora_cop_at_risk: 1850000,
      top_features: [
        {
          feature: "_prior_overdue_norm",
          label: "Historial de atraso en periodo previo",
          importance: 1.42,
        },
      ],
    },
    avg_nilm_coherence: 0.842,
    correlations: [
      {
        key: "peak_vs_ice",
        category: "consumo_hora",
        var_x: "peak_share",
        var_x_label: "Consumo en punta (%)",
        var_y: "ice_score",
        var_y_label: "ICE (0–100)",
        method: "spearman",
        coefficient: -0.684,
        p_value: 0.0001,
        strength: "fuerte",
        direction: "negativa",
        sample_size: 480,
        headline: "Mayor consumo en punta reduce el ICE (ρ = -0.68)",
        interpretation:
          "Concentrar energía entre 18:00 y 21:00 penaliza el desempeño relativo frente a pares.",
      },
      {
        key: "notifications_vs_mora",
        category: "notificaciones",
        var_x: "_notif_count",
        var_x_label: "Notificaciones recibidas",
        var_y: "delinquency_probability",
        var_y_label: "Probabilidad de mora",
        method: "spearman",
        coefficient: 0.412,
        p_value: 0.002,
        strength: "moderada",
        direction: "positiva",
        sample_size: 480,
        headline: "Mayor frecuencia de notificaciones coincide con mayor riesgo de mora (ρ = 0.41)",
        interpretation:
          "Las alertas previas concentran hogares que requieren alivio tarifario preventivo.",
      },
    ],
    key_findings: [
      {
        key: "hourly_peak_concentration",
        dimension: "hora",
        headline: "Hora crítica a las 19:00 (2.8x sobre el valle)",
        detail: "La ventana punta concentra 34,2% del consumo diario medido.",
        metric_label: "Relación pico / valle",
        metric_value: "2.8x",
      },
      {
        key: "segment_gap",
        dimension: "segmento",
        headline: "Brecha de 28.4 pts ICE entre Eficiente estable y Pico nocturno marcado",
        detail: "Diferencia estructural de desempeño frente a pares.",
        metric_label: "Brecha ICE",
        metric_value: "28.4 pts",
      },
    ],
    assumptions: ["Tarifa de referencia 890 COP/kWh"],
    generated_at: "2026-11-30T20:00:00Z",
  };
}

function mockHouseholdDetail(id: string, offerId: string): HouseholdDetailResponse {
  return {
    dataset_mode: "synthetic_demo",
    household_id: id,
    segment: "pico_nocturno",
    segment_label: "Pico nocturno marcado",
    peer_group: "Estrato 3",
    coverage_status: "sufficient",
    ice_score: 64.5,
    subindices: {
      curva_punta: 48.0,
      estabilidad: 74.0,
      carga_base: 72.0,
      calidad_electrica: 81.0,
    },
    tariff_risk: {
      score: 62.0,
      level: "alto",
      current_bill_cop: 220000,
      projected_bill_increase_cop: 33000,
      days_overdue: 10,
      delinquency_probability: 0.58,
      risk_drivers: ["Consumo concentrado en ventana punta (18:00–21:00)"],
      risk_driver_attributions: [
        {
          feature: "peak_share",
          label: "Consumo concentrado en ventana punta (18:00–21:00)",
          contribution: 0.24,
          direction: "increases_risk",
        },
        {
          feature: "load_factor",
          label: "Alta uniformidad del perfil horario",
          contribution: -0.07,
          direction: "reduces_risk",
        },
      ],
    },
    monthly_kwh: 280,
    days_observed: 30,
    anomaly_total_count: 14,
    peak_hours: [18, 19, 20],
    hourly_curve: Array.from({ length: 24 }, (_, h) => ({
      hour: h,
      hour_label: `${String(h).padStart(2, "0")}:00`,
      household_kwh: h >= 18 && h <= 20 ? 1.1 : 0.3,
      segment_avg_kwh: 0.45,
      is_anomaly: h === 19,
    })),
    anomalies: [
      {
        timestamp: "2026-10-05T19:00:00",
        hour: 19,
        observed_kwh: 2.35,
        expected_kwh: 0.92,
        z_score: 4.15,
        reason: "Pico anómalo de consumo horario por encima de la mediana robusta (MAD)",
      },
    ],
    end_uses: {
      layer_1_measured: {
        carga_base_pct: 24,
        bloque_diurno_pct: 36,
        pico_nocturno_pct: 35,
        componente_reactiva_o_picos_pct: 5,
        carga_base_kwh_month: 67.2,
        bloque_diurno_kwh_month: 100.8,
        pico_nocturno_kwh_month: 98.0,
        componente_reactiva_o_picos_kwh_month: 14.0,
        carga_base_cop_month: 52800,
        bloque_diurno_cop_month: 79200,
        pico_nocturno_cop_month: 77000,
        componente_reactiva_o_picos_cop_month: 11000,
      },
      layer_2_orientative: [
        {
          key: "paneles_solares",
          label: "Autogeneración / exportación solar",
          min_pct: 6,
          max_pct: 14,
          estimated_kwh_min: 16.8,
          estimated_kwh_max: 39.2,
          estimated_cop_min: 13200,
          estimated_cop_max: 30800,
          signal_status: "detectada",
          is_orientative_proxy: true,
        },
      ],
      coherence_score: 0.87,
      methodology_note: "Capa 2 orientativa",
    },
    recommendations: [
      {
        offer_id: offerId,
        title: `Acción ${offerId}`,
        category: "flexibilidad",
        description: "Descripción de prueba",
        saving_kwh_month: 16.5,
        saving_cop_month: 14685,
        peak_reduction_kw: 0.22,
        estimated_cost_cop: 0,
        rule_reason: "Señal punta",
        trigger_signal: "pico_nocturno_y_punta",
        trigger_signal_label: "Señal: Pico nocturno",
        linked_nilm_signal_key: "iluminacion_entretenimiento",
        projected_ice_delta: 4.2,
      },
    ],
  };
}

function renderWithRouter(ui: React.ReactElement, initialEntry = "/") {
  const router = createMemoryRouter(
    [
      {
        path: "*",
        element: (
          <AppStateProvider initialDataStatus={mockDataStatus()}>{ui}</AppStateProvider>
        ),
      },
    ],
    { initialEntries: [initialEntry] },
  );
  return render(<RouterProvider router={router} />);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("EnergiQ Frontend Critical Flows", () => {
  it("HouseholdCombobox supports keyboard navigation and shows visible API errors", async () => {
    const user = userEvent.setup();
    const onSelect = vi.fn();
    const listMock: HouseholdListResponse = {
      dataset_mode: "synthetic_demo",
      total: 2,
      page: 1,
      page_size: 20,
      items: [
        {
          household_id: "HH_0001",
          segment: "pico_nocturno",
          segment_label: "Pico nocturno marcado",
          ice_score: 52.3,
          tariff_risk_score: 65,
          tariff_risk_level: "alto",
          monthly_kwh: 280,
          potential_saving_kwh: 25,
          potential_saving_cop: 22000,
          coverage_status: "sufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
        {
          household_id: "HH_0002",
          segment: "eficiente_estable",
          segment_label: "Eficiente estable",
          ice_score: 84.1,
          tariff_risk_score: 20,
          tariff_risk_level: "bajo",
          monthly_kwh: 180,
          potential_saving_kwh: 12,
          potential_saving_cop: 10500,
          coverage_status: "sufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
      ],
    };

    const spy = vi.spyOn(apiClient, "getPortfolioHouseholds").mockResolvedValueOnce(listMock);

    render(
      <MotionProviders>
        <HouseholdCombobox currentId="HH_0001" onSelect={onSelect} />
      </MotionProviders>,
    );
    await user.click(screen.getByRole("button", { name: /Hogar: HH_0001/i }));

    await waitFor(() => expect(spy).toHaveBeenCalledTimes(1));
    const input = await screen.findByRole("combobox");
    expect(input).toBeInTheDocument();
    await user.keyboard("{ArrowDown}{Enter}");
    expect(onSelect).toHaveBeenCalledWith("HH_0002");

    // Verify visible error state instead of silent empty message
    vi.spyOn(apiClient, "getPortfolioHouseholds").mockRejectedValueOnce(
      new Error("Servicio temporalmente fuera de línea"),
    );
    await user.click(screen.getByRole("button", { name: /Hogar: HH_0001/i }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Servicio temporalmente fuera de línea",
    );
    expect(screen.getByRole("combobox")).toBeInTheDocument();
  });

  it("epm.auditoria renders supervised payment_model metrics, mode, silhouette sweep, NILM coherence, and correlations panel", async () => {
    const user = userEvent.setup();
    const status = mockDataStatus();
    renderWithRouter(
      <EpmAuditoriaRoute
        loaderData={status}
        params={{}}
        matches={[] as never}
      />,
      "/epm/auditoria",
    );

    expect(screen.getByText("Modelo supervisado de salud de pago")).toBeInTheDocument();
    expect(screen.getByText(/Validación temporal prospectiva/i)).toBeInTheDocument();
    expect(screen.getByText("0,892")).toBeInTheDocument();
    expect(screen.getByText("0,785")).toBeInTheDocument();
    expect(screen.getByText("0,112")).toBeInTheDocument();
    expect(screen.getByText("84,2%")).toBeInTheDocument();
    expect(screen.getByText(/k=4: 0,570/i)).toBeInTheDocument();
    expect(screen.getByText(/Normalización estratificada por estrato/i)).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /Correlaciones y Hallazgos/i }));
    expect(screen.getByText("Hora crítica a las 19:00 (2.8x sobre el valle)")).toBeInTheDocument();
    expect(screen.getByText("Mayor consumo en punta reduce el ICE (ρ = -0.68)")).toBeInTheDocument();
    expect(
      screen.getByText("Mayor frecuencia de notificaciones coincide con mayor riesgo de mora (ρ = 0.41)"),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Notificaciones" }));
    expect(
      screen.queryByText("Mayor consumo en punta reduce el ICE (ρ = -0.68)"),
    ).not.toBeInTheDocument();
    expect(
      screen.getByText("Mayor frecuencia de notificaciones coincide con mayor riesgo de mora (ρ = 0.41)"),
    ).toBeInTheDocument();
  });

  it("epm.el-nino scales chart using sample_households and displays CI 90% bands", () => {
    const sim: ElNinoSimulationResponse = {
      dataset_mode: "epm_real",
      preset: "base",
      sample_households: 5000,
      sample_avoided_peak_mw: 0.5,
      sample_saved_gwh: 0.12,
      sample_saved_cop: 106800000,
      cohort_scale_households: 250000,
      cohort_avoided_peak_mw: 25.0,
      cohort_saved_gwh: 6.0,
      cohort_saved_cop: 5340000000,
      avoided_peak_mw_ci90: { lower: 22.4, upper: 27.8 },
      saved_gwh_ci90: { lower: 5.3, upper: 6.7 },
      projected_high_risk_households: 420,
      protected_households_from_mora: 3100,
      sample_creg_surcharge_households: 180,
      cohort_creg_surcharge_households: 9000,
      creg_surcharge_cop_avoided: 420000000,
      equivalent_peak_homes: 24500,
      hydro_water_preserved_m3: 1567680,
      hydro_olympic_pools_equiv: 627.1,
      co2_avoided_tons_marginal: 3642.0,
      co2_avoided_tons_sin_avg: 1304.5,
      segment_contributions: [],
      peak_hours: [18, 19, 20],
      hourly_curve: Array.from({ length: 24 }, (_, h) => ({
        hour: h,
        hour_label: `${String(h).padStart(2, "0")}:00`,
        baseline_kw: 2000,
        flexible_kw: 1800,
      })),
      assumptions: ["Ventana punta oficial simulada: 18:00–21:00."],
    };

    renderWithRouter(
      <MotionProviders>
        <EpmElNinoRoute loaderData={sim} params={{}} matches={[] as never} />
      </MotionProviders>,
      "/epm/el-nino",
    );

    expect(screen.getByText(/n = 5\.000/i)).toBeInTheDocument();
    expect(screen.getByText("Descargar presets (CSV)")).toBeInTheDocument();
    expect(screen.getByText(/IC 90%: 22,4 – 27,8 MW/i)).toBeInTheDocument();
    expect(screen.getByText(/IC 90%: 5,30 – 6,70 GWh/i)).toBeInTheDocument();
  });

  it("epm.clientes displays N/D for null ice_score and syncs filters to URL", async () => {
    const user = userEvent.setup();
    const listData: HouseholdListResponse = {
      dataset_mode: "synthetic_demo",
      total: 1,
      page: 1,
      page_size: 20,
      items: [
        {
          household_id: "HH_0120",
          segment: "sin_cobertura",
          segment_label: "Cobertura insuficiente",
          ice_score: null,
          tariff_risk_score: 0,
          tariff_risk_level: "bajo",
          monthly_kwh: 0,
          potential_saving_kwh: 0,
          potential_saving_cop: 0,
          coverage_status: "insufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
      ],
    };

    renderWithRouter(
      <EpmClientesRoute loaderData={listData} params={{}} matches={[] as never} />,
      "/epm/clientes",
    );

    expect(screen.getByText("N/D")).toBeInTheDocument();
    const riskSelect = screen.getByLabelText("Riesgo tarifario");
    await user.selectOptions(riskSelect, "alto");
    expect((riskSelect as HTMLSelectElement).value).toBe("alto");
  });

  it("hogar.$id avoids stale-offer double-fetch across household transitions and handles 404 ErrorBoundary", async () => {
    const simSpy = vi
      .spyOn(apiClient, "simulateHousehold")
      .mockImplementation(async (hhId, payload) => ({
        household_id: hhId,
        selected_offer_ids: payload.selected_offer_ids,
        saving_kwh_month: 16.5,
        saving_cop_month: 14685,
        new_estimated_bill_cop: 205315,
        peak_reduction_kw: 0.22,
        collective_mw_if_adopted: 55.0,
        projected_ice_score: 68.7,
        projected_delinquency_probability: 0.48,
      }));
    vi.spyOn(apiClient, "explainHousehold").mockResolvedValue({
      household_id: "HH_0001",
      question_key: "why_ice",
      headline: "Tu ICE es 64.5/100",
      explanation: "Explicación local verificada.",
      key_numbers: { ice_score: 64.5 },
    });

    const hh1 = mockHouseholdDetail("HH_0001", "OFF_HH1");
    const hh2 = mockHouseholdDetail("HH_0002", "OFF_HH2");

    const router = createMemoryRouter(
      [
        {
          path: "/hogar/:id",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={{ ...mockDataStatus(), default_household_id: "H15" }}>
                <HouseholdDetailRoute loaderData={hh1} params={{ id: "HH_0001" }} matches={[] as never} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/hogar/HH_0001"] },
    );

    const { rerender } = render(<RouterProvider router={router} />);
    await waitFor(() => expect(simSpy).toHaveBeenCalledTimes(1));
    expect(screen.getByLabelText("Aumenta riesgo")).toHaveTextContent("+");
    expect(screen.getByLabelText("Reduce riesgo")).toHaveTextContent("−");
    expect(simSpy).toHaveBeenLastCalledWith(
      "HH_0001",
      { selected_offer_ids: ["OFF_HH1"] },
      expect.any(AbortSignal),
    );

    // Rerender with HH_0002: keyed workspace must send ONLY OFF_HH2, never OFF_HH1 against HH_0002
    const router2 = createMemoryRouter(
      [
        {
          path: "/hogar/:id",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={{ ...mockDataStatus(), default_household_id: "H15" }}>
                <HouseholdDetailRoute loaderData={hh2} params={{ id: "HH_0002" }} matches={[] as never} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/hogar/HH_0002"] },
    );
    rerender(<RouterProvider router={router2} />);

    await waitFor(() => expect(simSpy).toHaveBeenCalledTimes(2));
    expect(simSpy).toHaveBeenLastCalledWith(
      "HH_0002",
      { selected_offer_ids: ["OFF_HH2"] },
      expect.any(AbortSignal),
    );

    function ErrorBoundaryTestWrapper() {
      const routeErr = useRouteError();
      return (
        <MotionProviders>
          <AppStateProvider initialDataStatus={{ ...mockDataStatus(), default_household_id: "H15" }}>
            <HouseholdErrorBoundary error={routeErr} params={{ id: "UNKNOWN" }} />
          </AppStateProvider>
        </MotionProviders>
      );
    }

    const errorRouter = createMemoryRouter(
      [
        {
          path: "/hogar/:id",
          loader: () => {
            throw new Response("Hogar 'UNKNOWN' no encontrado", { status: 404 });
          },
          HydrateFallback: () => null,
          element: <div />,
          errorElement: <ErrorBoundaryTestWrapper />,
        },
      ],
      { initialEntries: ["/hogar/UNKNOWN"] },
    );
    render(<RouterProvider router={errorRouter} />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Hogar no encontrado (404)");
    expect(screen.getByRole("link", { name: /Ir al hogar H15/i })).toHaveAttribute("href", "/hogar/H15");
  });

  it("SectionTabs switches panels by click and keyboard while preserving hidden=until-found", async () => {
    const user = userEvent.setup();

    function TabsHarness() {
      const [active, setActive] = useState("tab1");
      return (
        <MotionProviders>
          <SectionTabs
            ariaLabel="Secciones de prueba"
            activeTabId={active}
            onChange={setActive}
            tabs={[
              { id: "tab1", label: "Curva 24h", content: <p>Contenido curva</p> },
              { id: "tab2", label: "Usos Finales", content: <p>Contenido usos</p> },
            ]}
          />
        </MotionProviders>
      );
    }

    render(<TabsHarness />);
    const tab1 = screen.getByRole("tab", { name: "Curva 24h" });
    const tab2 = screen.getByRole("tab", { name: "Usos Finales" });

    expect(tab1).toHaveAttribute("aria-selected", "true");
    expect(tab2).toHaveAttribute("aria-selected", "false");

    const panels = screen.getAllByRole("tabpanel", { hidden: true });
    expect(panels[0]).not.toHaveAttribute("hidden");
    expect(panels[1]).toHaveAttribute("hidden", "until-found");

    tab1.focus();
    await user.keyboard("{ArrowRight}");
    expect(tab2).toHaveAttribute("aria-selected", "true");
    expect(panels[1]).not.toHaveAttribute("hidden");
    expect(panels[0]).toHaveAttribute("hidden", "until-found");
  });

  it("EnergyGridIntro respects prefers-reduced-motion and supports Saltar/Escape on replay", async () => {
    const user = userEvent.setup();
    const originalMatchMedia = window.matchMedia;

    // 1. Reduced motion -> omitted immediately even on replay
    window.matchMedia = vi.fn().mockReturnValue({
      matches: true,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }) as unknown as typeof window.matchMedia;
    const { rerender } = render(
      <MotionProviders>
        <EnergyGridIntro replayTick={1} />
      </MotionProviders>,
    );
    expect(screen.queryByRole("dialog", { name: /Secuencia de inicio/i })).not.toBeInTheDocument();

    // 2. Motion allowed + replay -> renders HUD and closes on Saltar click
    window.matchMedia = vi.fn().mockReturnValue({
      matches: false,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }) as unknown as typeof window.matchMedia;
    rerender(
      <MotionProviders>
        <EnergyGridIntro replayTick={2} />
      </MotionProviders>,
    );
    expect(screen.getByRole("dialog", { name: /Secuencia de inicio/i })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Saltar/i }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /Secuencia de inicio/i })).not.toBeInTheDocument();
    });

    // 3. Replay again -> closes on Escape key
    rerender(
      <MotionProviders>
        <EnergyGridIntro replayTick={3} />
      </MotionProviders>,
    );
    expect(screen.getByRole("dialog", { name: /Secuencia de inicio/i })).toBeInTheDocument();
    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /Secuencia de inicio/i })).not.toBeInTheDocument();
    });

    window.matchMedia = originalMatchMedia;
  });

  it("WorkspaceLayout bridges AppShell without duplicate sidebars and Modo Hogar uses default_household_id", async () => {
    const user = userEvent.setup();
    const { default: WorkspaceLayout } = await import("~/routes/workspace-layout");
    const status = {
      ...mockDataStatus(),
      dataset_mode: "epm_real" as const,
      default_household_id: "H15",
      payment_model: {
        supervised_model_used: true,
        model_name: "HistGradientBoostingClassifier",
        model_mode: "panel_oof_groupkfold",
        cv_folds: 5,
        positive_rate: 0.41,
        roc_auc: 0.84,
        pr_auc: 0.78,
        brier_score: 0.16,
        mora_cop_at_risk: 920000,
        top_features: [{ feature: "bill_ratio", label: "Relación factura", importance: 0.45 }],
        model_benchmark: [
          {
            model_name: "HistGradientBoostingClassifier",
            roc_auc: 0.84,
            pr_auc: 0.78,
            brier_score: 0.16,
            selected: true,
          },
          {
            model_name: "LogisticRegression",
            roc_auc: 0.79,
            pr_auc: 0.72,
            brier_score: 0.19,
            selected: false,
          },
        ],
      },
      correlations: [
        {
          key: "mora_vs_peak",
          category: "mora_riesgo",
          var_x: "peak_share",
          var_x_label: "Consumo en punta (%)",
          var_y: "delinquency_probability",
          var_y_label: "Probabilidad de mora",
          method: "spearman",
          coefficient: 0.48,
          p_value: 0.012,
          q_value: 0.024,
          strength: "moderada",
          direction: "positiva",
          sample_size: 22,
          headline: "Concentración en punta acompaña mayor mora",
          interpretation: "Evidencia positiva.",
        },
      ],
    };

    const router = createMemoryRouter(
      [
        {
          element: <WorkspaceLayout />,
          children: [
            {
              path: "/epm/auditoria",
              element: <EpmAuditoriaRoute loaderData={status} params={{}} matches={[] as never} />,
            },
            {
              path: "/hogar/:id",
              element: <div>Ficha destino H15</div>,
            },
          ],
        },
      ],
      { initialEntries: ["/epm/auditoria"] },
    );

    const { container } = render(
      <MotionProviders>
        <AppStateProvider initialDataStatus={status}>
          <RouterProvider router={router} />
        </AppStateProvider>
      </MotionProviders>,
    );

    // Only 1 <aside>, 1 <header>, and 1 <main id="main-content"> (zero double shell)
    expect(container.querySelectorAll("aside")).toHaveLength(1);
    expect(container.querySelectorAll("header")).toHaveLength(1);
    expect(screen.getAllByRole("main")).toHaveLength(1);
    expect(screen.getByRole("heading", { level: 1 })).toHaveTextContent("Auditoría Metodológica");
    expect(screen.getByText(/Benchmark comparativo de modelos/i)).toBeInTheDocument();
    expect(screen.getByText(/q = 0,024/i)).toBeInTheDocument();

    // Clicking Modo Hogar navigates to /hogar/H15 (never hardcoded HH_0001)
    await user.click(screen.getByRole("button", { name: /Modo Hogar/i }));
    expect(await screen.findByText("Ficha destino H15")).toBeInTheDocument();
  });

  it("components and context never import from ~/routes/ (prevents Vite route-module context split)", async () => {
    const fs = await import("node:fs");
    const path = await import("node:path");
    const roots = [
      path.resolve(process.cwd(), "app/components"),
      path.resolve(process.cwd(), "app/context"),
    ];
    const collectFiles = (dir: string): string[] => {
      if (!fs.existsSync(dir)) return [];
      const out: string[] = [];
      for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
        const full = path.join(dir, entry.name);
        if (entry.isDirectory()) out.push(...collectFiles(full));
        else if (/\.(ts|tsx)$/.test(entry.name)) out.push(full);
      }
      return out;
    };

    const violations: string[] = [];
    for (const rootDir of roots) {
      for (const file of collectFiles(rootDir)) {
        const content = fs.readFileSync(file, "utf-8");
        if (/from\s+["']~\/routes\//.test(content)) {
          violations.push(path.relative(process.cwd(), file));
        }
      }
    }
    expect(violations).toEqual([]);
  });

  it("TechnicalGuideModal renders accessible Motion dialog and closes on Escape", async () => {
    const user = userEvent.setup();
    const onClose = vi.fn();

    renderWithRouter(
      <MotionProviders>
        <TechnicalGuideModal open={true} onClose={onClose} />
      </MotionProviders>,
    );

    const dialog = await screen.findByRole("dialog", { name: /Guía técnica/i });
    expect(dialog).toHaveAttribute("aria-modal", "true");
    expect(dialog).toHaveAttribute("data-lenis-prevent");
    expect(dialog).toHaveAttribute("data-lenis-prevent-wheel");
    expect(dialog).toHaveAttribute("data-lenis-prevent-touch");
    expect(dialog).toHaveClass("overflow-y-auto", "overscroll-contain");
    await user.keyboard("{Escape}");
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("HourlyCurveTooltip and HourlyCurveChart render clean tooltip, anomaly counts, days_observed, and formatted timestamps", () => {
    const hh = mockHouseholdDetail("H15", "OFF_1");
    render(
      <MotionProviders>
        <div>
          <HourlyCurveChart household={hh} />
          <HourlyCurveTooltip
            active={true}
            householdId="H15"
            segmentLabel="Pico nocturno marcado"
            payload={[
              {
                payload: {
                  label: "19:00",
                  kw: 1.24,
                  segmentAvgKw: 0.45,
                  anomalyKw: 1.24,
                },
              },
            ]}
          />
          <IceSummaryCard household={hh} />
        </div>
      </MotionProviders>,
    );

    expect(screen.getByText(/14 anomalías severas/i)).toBeInTheDocument();
    expect(screen.getByText(/en 30 días/i)).toBeInTheDocument();
    expect(screen.getByText(/Eventos más severos \(top 6 por \|Z-MAD\|\)/i)).toBeInTheDocument();
    expect(screen.getByText(/2026-10-05 · 19:00/i)).toBeInTheDocument();

    expect(screen.getByText("Franja con anomalías recurrentes")).toBeInTheDocument();
    expect(screen.getByText(/Hogar H15:/)).toBeInTheDocument();
    expect(screen.getByText(/1,24 kW/)).toBeInTheDocument();
    expect(screen.getByText(/Promedio Pico nocturno marcado:/)).toBeInTheDocument();
    expect(screen.queryByText(/N\/D kW/i)).not.toBeInTheDocument();
    expect(screen.queryByText(/kW kW/i)).not.toBeInTheDocument();
    expect(screen.queryAllByText(/Hora con anomalía/i)).toHaveLength(0);

    // Peer-group relative smoothing micro-note in IceSummaryCard
    expect(screen.getByText(/relativos al grupo par/i)).toBeInTheDocument();
    expect(screen.getByText(/suavizado/i)).toBeInTheDocument();

    // Thousand-separator formatting + hidden recurrent-anomaly legend when no hourly markers exist
    const noDotsHousehold: HouseholdDetailResponse = {
      ...hh,
      household_id: "H01",
      anomaly_total_count: 1234,
      days_observed: 501,
      hourly_curve: hh.hourly_curve.map((pt) => ({ ...pt, is_anomaly: false })),
    };
    const { container: noDotsContainer } = render(
      <MotionProviders>
        <HourlyCurveChart household={noDotsHousehold} />
      </MotionProviders>,
    );
    expect(screen.getByText(/1\.234 anomalías severas/i)).toBeInTheDocument();
    expect(screen.getByText(/en 501 días/i)).toBeInTheDocument();
    expect(
      noDotsContainer.querySelector('[data-has-recurrent-anomalies="false"]'),
    ).not.toBeNull();
  });

  it("ElNinoCurveTooltip and EpmElNinoRoute explain 65%/35% physics, adapt 3-segment grid, and display kW/hogar en punta", () => {
    const sim: ElNinoSimulationResponse = {
      dataset_mode: "epm_real",
      preset: "ambicioso",
      sample_households: 22,
      sample_avoided_peak_mw: 0.01,
      sample_saved_gwh: 0.02,
      sample_saved_cop: 15400000,
      cohort_scale_households: 250000,
      cohort_avoided_peak_mw: 28.4,
      cohort_saved_gwh: 7.2,
      cohort_saved_cop: 5544000000,
      avoided_peak_mw_ci90: { lower: 24.1, upper: 32.5 },
      saved_gwh_ci90: { lower: 6.1, upper: 8.3 },
      projected_high_risk_households: 18000,
      protected_households_from_mora: 4200,
      sample_creg_surcharge_households: 3,
      cohort_creg_surcharge_households: 34091,
      creg_surcharge_cop_avoided: 122588128,
      equivalent_peak_homes: 26000,
      hydro_water_preserved_m3: 1881226,
      hydro_olympic_pools_equiv: 752.5,
      co2_avoided_tons_marginal: 4370.4,
      co2_avoided_tons_sin_avg: 1565.4,
      segment_contributions: [
        {
          segment: "eficiente_estable",
          label: "Eficiente estable",
          households_count: 14,
          avg_peak_kw: 0.62,
          avoided_peak_mw: 16.2,
          share_pct: 57.0,
        },
        {
          segment: "pico_nocturno",
          label: "Pico nocturno marcado",
          households_count: 5,
          avg_peak_kw: 0.94,
          avoided_peak_mw: 8.1,
          share_pct: 28.5,
        },
        {
          segment: "continuo_alto",
          label: "Consumo continuo alto",
          households_count: 3,
          avg_peak_kw: 0.85,
          avoided_peak_mw: 4.1,
          share_pct: 14.5,
        },
      ],
      peak_hours: [18, 19, 20],
      hourly_curve: Array.from({ length: 24 }, (_, h) => ({
        hour: h,
        hour_label: `${String(h).padStart(2, "0")}:00`,
        baseline_kw: 20,
        flexible_kw: h >= 18 && h <= 20 ? 15 : 21,
      })),
      assumptions: ["Ventana punta oficial simulada: 18:00–21:00."],
    };

    const { container } = renderWithRouter(
      <MotionProviders>
        <div>
          <EpmElNinoRoute loaderData={sim} params={{}} matches={[] as never} />
          <ElNinoCurveTooltip
            active={true}
            payload={[
              { payload: { label: "19:00", baselineMw: 120.5, flexibleMw: 98.2 } },
            ]}
          />
          <ElNinoCurveTooltip
            active={true}
            payload={[
              { payload: { label: "14:00", baselineMw: 80.0, flexibleMw: 84.5 } },
            ]}
          />
          <ElNinoCurveTooltip
            active={true}
            payload={[
              { payload: { label: "03:00", baselineMw: 40.0, flexibleMw: 40.0 } },
            ]}
          />
        </div>
      </MotionProviders>,
      "/epm/el-nino",
    );

    expect(
      screen.getByText(/35% ahorro neto y 65% carga desplazada a horario valle/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/14 hogares · 0,62 kW\/hogar en punta/i)).toBeInTheDocument();
    expect(screen.getByText(/5 hogares · 0,94 kW\/hogar en punta/i)).toBeInTheDocument();
    expect(container.querySelector(".xl\\:grid-cols-3")).not.toBeNull();
    expect(container.querySelector(".xl\\:grid-cols-4")).toBeNull();

    expect(screen.getByText("Recorte en punta")).toHaveClass("bg-epm-tint", "text-epm-deep");
    expect(screen.getByText("Carga desplazada a valle")).toHaveClass("bg-peak-tint");
    expect(screen.getByText("Sin cambio (fuera de intervención)")).toHaveClass("bg-canvas");

    const twoSegSim: ElNinoSimulationResponse = {
      ...sim,
      segment_contributions: (sim.segment_contributions ?? []).slice(0, 2),
    };
    const { container: twoSegContainer } = renderWithRouter(
      <MotionProviders>
        <EpmElNinoRoute loaderData={twoSegSim} params={{}} matches={[] as never} />
      </MotionProviders>,
      "/epm/el-nino",
    );
    expect(twoSegContainer.querySelector(".xl\\:grid-cols-2")).not.toBeNull();
    expect(twoSegContainer.querySelector(".xl\\:grid-cols-3")).toBeNull();
  });

  it("HouseholdCombobox marks dropdown scrollable area with data-lenis-prevent and overscroll-contain", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getPortfolioHouseholds").mockResolvedValueOnce({
      dataset_mode: "synthetic_demo",
      total: 1,
      page: 1,
      page_size: 20,
      items: [
        {
          household_id: "H15",
          segment: "pico_nocturno",
          segment_label: "Pico nocturno marcado",
          ice_score: 52.3,
          tariff_risk_score: 65,
          tariff_risk_level: "alto",
          monthly_kwh: 280,
          potential_saving_kwh: 25,
          potential_saving_cop: 22000,
          coverage_status: "sufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
      ],
    });

    render(
      <MotionProviders>
        <HouseholdCombobox currentId="H15" onSelect={vi.fn()} />
      </MotionProviders>,
    );

    await user.click(screen.getByRole("button", { name: /Hogar: H15/i }));
    const listbox = await screen.findByRole("listbox");
    expect(listbox).toHaveAttribute("data-lenis-prevent");
    expect(listbox).toHaveClass("overscroll-contain");
  });

  it("AppShell hides Secciones de la ficha in residential mode and HouseholdDetail opens local EPM advisory modal", async () => {
    const user = userEvent.setup();
    const hh = mockHouseholdDetail("H15", "OFF_1");

    vi.spyOn(apiClient, "simulateHousehold").mockResolvedValue({
      household_id: "H15",
      selected_offer_ids: ["OFF_1"],
      saving_kwh_month: 16.5,
      saving_cop_month: 14685,
      new_estimated_bill_cop: 205315,
      peak_reduction_kw: 0.22,
      collective_mw_if_adopted: 55.0,
      projected_ice_score: 68.7,
      projected_delinquency_probability: 0.48,
    });
    vi.spyOn(apiClient, "explainHousehold").mockResolvedValue({
      household_id: "H15",
      question_key: "why_ice",
      headline: "Tu ICE es 64.5/100",
      explanation: "Explicación local verificada.",
      key_numbers: { ice_score: 64.5 },
    });

    renderWithRouter(
      <MotionProviders>
        <HouseholdDetailRoute loaderData={hh} params={{ id: "H15" }} matches={[] as never} />
      </MotionProviders>,
      "/hogar/H15",
    );

    expect(screen.queryByText("Secciones de la ficha")).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /Plan de Alivio y Explicador/i }));
    const advisoryBtn = await screen.findByRole("button", { name: /Solicitar asesoría con EPM/i });
    await user.click(advisoryBtn);

    const dialog = await screen.findByRole("dialog", { name: /Asesoría personalizada EPM/i });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveTextContent(/Acción OFF_1/i);

    await user.click(screen.getByRole("button", { name: /Registrar solicitud local/i }));
    expect(await screen.findByText(/EPM-LOC-H15-1ACC-LLA/i)).toBeInTheDocument();
  });

  it("EpmClientesRoute exposes bidirectional sort options, clickable column headers, and removable filter chips", async () => {
    const user = userEvent.setup();
    const listData: HouseholdListResponse = {
      dataset_mode: "epm_real",
      total: 1,
      page: 1,
      page_size: 20,
      items: [
        {
          household_id: "H15",
          segment: "carga_base_elevada",
          segment_label: "Carga base elevada",
          ice_score: 15.3,
          tariff_risk_score: 78,
          tariff_risk_level: "alto",
          monthly_kwh: 97,
          potential_saving_kwh: 48,
          potential_saving_cop: 37943,
          coverage_status: "sufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
      ],
    };

    renderWithRouter(
      <EpmClientesRoute loaderData={listData} params={{}} matches={[] as never} />,
      "/epm/clientes?risk_level=alto",
    );

    const sortSelect = screen.getByLabelText("Ordenar por") as HTMLSelectElement;
    await user.selectOptions(sortSelect, "monthly_kwh:desc");
    expect(sortSelect.value).toBe("monthly_kwh:desc");

    const consumoTh = screen.getByRole("columnheader", { name: /Consumo/i });
    expect(consumoTh).toHaveAttribute("aria-sort", "descending");

    await user.click(screen.getByRole("button", { name: /Consumo/i }));
    expect(sortSelect.value).toBe("monthly_kwh:asc");
    expect(consumoTh).toHaveAttribute("aria-sort", "ascending");

    const removeChip = screen.getByRole("button", { name: /Quitar filtro Riesgo: Alto/i });
    await user.click(removeChip);
    expect(screen.queryByRole("button", { name: /Quitar filtro Riesgo: Alto/i })).not.toBeInTheDocument();
  });

  it("HouseholdCombobox closes on Escape when the search input is focused and restores focus to trigger", async () => {
    const user = userEvent.setup();
    vi.spyOn(apiClient, "getPortfolioHouseholds").mockResolvedValueOnce({
      dataset_mode: "epm_real",
      total: 1,
      page: 1,
      page_size: 20,
      items: [
        {
          household_id: "H15",
          segment: "carga_base_elevada",
          segment_label: "Carga base elevada",
          ice_score: 15.3,
          tariff_risk_score: 78,
          tariff_risk_level: "alto",
          monthly_kwh: 97,
          potential_saving_kwh: 48,
          potential_saving_cop: 37943,
          coverage_status: "sufficient",
          zero_cost_offers_count: 0,
          zero_cost_saving_cop_month: 0,
        },
      ],
    });

    render(
      <MotionProviders>
        <HouseholdCombobox currentId="H15" onSelect={vi.fn()} />
      </MotionProviders>,
    );

    const trigger = screen.getByRole("button", { name: /Hogar: H15/i });
    await user.click(trigger);

    const comboboxInput = await screen.findByRole("combobox");
    comboboxInput.focus();
    expect(comboboxInput).toHaveFocus();
    expect(screen.getByRole("listbox")).toBeInTheDocument();

    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("listbox")).not.toBeInTheDocument();
    });
    expect(trigger).toHaveFocus();
  });

  it("LocalExplainerPanel translates personal_peak_hour to Spanish label and formats HH:00", () => {
    render(
      <MotionProviders>
        <LocalExplainerPanel
          activeChip="why_ice"
          onSelectChip={vi.fn()}
          explainResult={{
            household_id: "H15",
            question_key: "why_ice",
            headline: "Tu ICE es 15.3/100",
            explanation: "Detalle trazable del medidor AMI.",
            key_numbers: {
              ice_score: 15.3,
              personal_peak_hour: 21,
            },
          }}
        />
      </MotionProviders>,
    );

    expect(screen.getByText("Hora pico personal 24h")).toBeInTheDocument();
    expect(screen.getByText("21:00")).toBeInTheDocument();
    expect(screen.queryByText("personal_peak_hour")).not.toBeInTheDocument();
  });

  it("print layout adds page breaks, heading break-after-avoid, fixed print chart box, and static EPM channels", () => {
    const hh = mockHouseholdDetail("H06", "OFF_1");
    const { container } = render(
      <MotionProviders>
        <div>
          <SectionTabs
            ariaLabel="Secciones"
            activeTabId="curva"
            onChange={vi.fn()}
            tabs={[
              {
                id: "curva",
                label: "Curva 24h",
                printTitle: "Curva horaria 24h y anomalías",
                content: <HourlyCurveChart household={hh} />,
              },
            ]}
          />
          <EpmAdvisoryCard household={hh} selectedOfferIds={["OFF_1"]} simResult={null} />
        </div>
      </MotionProviders>,
    );

    const panel = container.querySelector('[role="tabpanel"]');
    expect(panel).toHaveClass("print-tab-panel");
    const printHeading = screen.getByText("Curva horaria 24h y anomalías");
    expect(printHeading).toHaveClass("print-only", "print-section-heading");
    expect(container.querySelector(".print-only.print-chart-box")).not.toBeNull();
    expect(container.querySelector(".no-print")).not.toBeNull();

    const modalTrigger = screen.getByRole("button", { name: /Solicitar asesoría con EPM/i });
    expect(modalTrigger).toHaveClass("no-print");
    expect(screen.getByText(/Canales oficiales de atención EPM/i)).toBeInTheDocument();
    expect(screen.getByText(/604 44 44 115/)).toBeInTheDocument();
  });

  it("exportHouseholdPdf assigns a clean PDF filename title, calls window.print, and restores document.title on afterprint", () => {
    const originalTitle = document.title;
    document.title = "EnergiQ — Del Medidor a la Acción";
    const printSpy = vi.spyOn(window, "print").mockImplementation(() => {
      expect(document.title).toBe("EnergiQ_Ficha_H01");
    });

    exportHouseholdPdf("H01");
    expect(printSpy).toHaveBeenCalledTimes(1);

    window.dispatchEvent(new Event("afterprint"));
    expect(document.title).toBe("EnergiQ — Del Medidor a la Acción");

    document.title = originalTitle;
  });
});
