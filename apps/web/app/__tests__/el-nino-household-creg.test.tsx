import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MotionProviders } from "~/components/MotionProviders";
import { HourlyCurveChart } from "~/components/household/HourlyCurveChart";
import { AppStateProvider } from "~/context/AppStateContext";
import {
  apiClient,
  type DataStatusResponse,
  type ElNinoSimulationResponse,
  type HouseholdDetailResponse,
} from "~/lib/api/client";
import EpmElNinoRoute from "~/routes/epm.el-nino";
import HouseholdDetailRoute from "~/routes/hogar.$id";

function buildMinimalDataStatus(): DataStatusResponse {
  return {
    dataset_mode: "epm_real",
    default_household_id: "H15",
    total_households: 22,
    sufficient_households: 22,
    insufficient_households: 0,
    temporal_coverage_days: 30,
    active_subindices: ["curva_punta", "estabilidad", "carga_base", "calidad_electrica"],
    has_power_quality: true,
    has_notifications: false,
    active_k: 4,
    peer_stratification_used: false,
    sensitivity: [
      { scheme: "Base (Experto)", spearman_rho: 1.0, mean_rank_shift: 0.0, top_20_agreement: 1.0 },
    ],
    silhouette_rows: [
      { segment: "eficiente_estable", label: "Eficiente estable", count: 14, silhouette: 0.58 },
    ],
    silhouette_sweep: { "k=3": 0.44, "k=4": 0.51, "k=5": 0.46 },
    payment_model: {
      supervised_model_used: true,
      model_name: "HistGradientBoostingClassifier",
      model_mode: "panel_oof_groupkfold",
      cv_folds: 5,
      positive_rate: 0.41,
      roc_auc: 0.84,
      pr_auc: 0.78,
      brier_score: 0.16,
      mora_cop_at_risk: 1950000,
      top_features: [],
    },
    avg_nilm_coherence: 0.86,
    correlations: [],
    key_findings: [],
    assumptions: ["Sin estrato ni notificaciones de app en EPM real."],
    generated_at: "2026-12-02T22:00:00Z",
  };
}

function buildHousehold24hCreg(): HouseholdDetailResponse {
  return {
    dataset_mode: "epm_real",
    household_id: "H15",
    segment: "pico_diurno",
    segment_label: "Pico diurno y regadera",
    peer_group: "Portafolio global",
    coverage_status: "sufficient",
    ice_score: 58.4,
    subindices: {
      curva_punta: 61.0,
      estabilidad: 52.0,
      carga_base: 57.0,
      calidad_electrica: 64.0,
    },
    tariff_risk: {
      score: 71.5,
      level: "alto",
      current_bill_cop: 280000,
      projected_bill_increase_cop: 42000,
      days_overdue: 12,
      delinquency_probability: 0.68,
      risk_drivers: ["Consumo sobre meta CREG 101 120 (>110%)"],
      risk_driver_attributions: [],
    },
    monthly_kwh: 350,
    days_observed: 30,
    anomaly_total_count: 6,
    personal_peak_hour: 14,
    personal_peak_kw: 1.45,
    peak_regime: "diurno",
    creg_101_120: {
      meta_daily_kwh: 9.2,
      recent_daily_kwh: 11.67,
      ratio_pct: 126.8,
      band: "recargo_gt_110",
      excess_kwh_month: 74.1,
      surcharge_factor: 1.3,
    },
    peak_hours: [18, 19, 20],
    hourly_curve: Array.from({ length: 24 }, (_, h) => ({
      hour: h,
      hour_label: `${String(h).padStart(2, "0")}:00`,
      household_kwh: h === 14 ? 1.45 : h >= 18 && h <= 20 ? 0.85 : 0.35,
      segment_avg_kwh: 0.48,
      is_anomaly: h === 14,
    })),
    anomalies: [
      {
        timestamp: "2026-10-12T14:00:00",
        hour: 14,
        observed_kwh: 2.8,
        expected_kwh: 1.1,
        z_score: 4.4,
        reason: "Pico corto diurno compatible con calentador o ducha.",
      },
    ],
    end_uses: {
      layer_1_measured: {
        carga_base_pct: 20,
        bloque_diurno_pct: 48,
        pico_nocturno_pct: 24,
        componente_reactiva_o_picos_pct: 8,
        carga_base_kwh_month: 70,
        bloque_diurno_kwh_month: 168,
        pico_nocturno_kwh_month: 84,
        componente_reactiva_o_picos_kwh_month: 28,
        carga_base_cop_month: 56000,
        bloque_diurno_cop_month: 134400,
        pico_nocturno_cop_month: 67200,
        componente_reactiva_o_picos_cop_month: 22400,
      },
      layer_2_orientative: [
        {
          key: "ducha_picos_cortos",
          label: "Ducha eléctrica / picos térmicos cortos",
          min_pct: 14,
          max_pct: 24,
          estimated_kwh_min: 49,
          estimated_kwh_max: 84,
          estimated_cop_min: 39200,
          estimated_cop_max: 67200,
          signal_status: "detectada",
          is_orientative_proxy: true,
        },
        {
          key: "refrigeracion_standby",
          label: "Refrigeración y cargas continuas",
          min_pct: 16,
          max_pct: 24,
          estimated_kwh_min: 56,
          estimated_kwh_max: 84,
          estimated_cop_min: 44800,
          estimated_cop_max: 67200,
          signal_status: "moderada",
          is_orientative_proxy: true,
        },
      ],
      coherence_score: 0.89,
      methodology_note: "Estimación orientativa sin submedición.",
    },
    recommendations: [
      {
        offer_id: "eficiencia_profunda",
        title: "Gestión de ducha eléctrica",
        category: "eficiencia",
        description: "Reducir potencia y duración en picos térmicos cortos.",
        saving_kwh_month: 26.5,
        saving_cop_month: 21200,
        peak_reduction_kw: 0.28,
        estimated_cost_cop: 0,
        rule_reason: "Alta intensidad de picos cortos en medidor AMI.",
        trigger_signal: "picos_cortos_ducha",
        trigger_signal_label: "Señal: Picos cortos térmicos",
        linked_nilm_signal_key: "ducha_picos_cortos",
        projected_ice_delta: 6.1,
      },
    ],
  };
}

function renderInApp(ui: React.ReactElement, initialPath: string) {
  const router = createMemoryRouter(
    [
      {
        path: "*",
        element: (
          <MotionProviders>
            <AppStateProvider initialDataStatus={buildMinimalDataStatus()}>{ui}</AppStateProvider>
          </MotionProviders>
        ),
      },
    ],
    { initialEntries: [initialPath] },
  );
  return render(<RouterProvider router={router} />);
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Block B Issue #31: El Nino COP/CREG 101 120, full assumptions, 24h peak and NILM bridge", () => {
  it("renders all result.assumptions without truncation and shows COP and CREG 101 120 KPIs on /epm/el-nino", () => {
    const assumptions = [
      "Supuesto 1: Escalamiento lineal 22 -> 250.000 hogares (≈ 8,5% base EPM) con IC 90% bootstrap.",
      "Supuesto 2: Física 65% traslado a valle y 35% conservación neta (Brattle / LBNL).",
      "Supuesto 3: Meta individual CREG 101 120 / 126 / 142 de 2026 (<90% incentivo, >110% recargo).",
      "Supuesto 4: Exención regulatoria automática para modalidad PREPAGO (CREG 101 120).",
      "Supuesto 5: Valoración COP con tarifa efectiva real del hogar sin doble conteo de choque.",
      "Supuesto 6: Ventana punta oficial SIN 18:00–20:59 según operación XM.",
    ];

    const sim: ElNinoSimulationResponse = {
      dataset_mode: "epm_real",
      preset: "base",
      sample_households: 22,
      sample_avoided_peak_mw: 0.001,
      sample_saved_gwh: 0.0004,
      sample_saved_cop: 56612,
      cohort_scale_households: 250000,
      cohort_avoided_peak_mw: 4.352,
      cohort_saved_gwh: 0.83,
      cohort_saved_cop: 643314886,
      avoided_peak_mw_ci90: { lower: 3.899, upper: 4.753 },
      saved_gwh_ci90: { lower: 0.737, upper: 0.898 },
      sample_high_risk_households: 6,
      projected_high_risk_households: 68182,
      protected_households_from_mora: 931,
      sample_creg_surcharge_households: 3,
      cohort_creg_surcharge_households: 34091,
      creg_surcharge_cop_avoided: 122588128,
      equivalent_peak_homes: 4800,
      hydro_water_preserved_m3: 293942,
      hydro_olympic_pools_equiv: 117.6,
      co2_avoided_tons_marginal: 682.9,
      co2_avoided_tons_sin_avg: 244.6,
      segment_contributions: [],
      peak_hours: [18, 19, 20],
      hourly_curve: Array.from({ length: 24 }, (_, h) => ({
        hour: h,
        hour_label: `${String(h).padStart(2, "0")}:00`,
        baseline_kw: 10,
        flexible_kw: h >= 18 && h <= 20 ? 8 : 11,
      })),
      assumptions,
    };

    renderInApp(<EpmElNinoRoute loaderData={sim} params={{}} matches={[] as never} />, "/epm/el-nino");

    for (const line of assumptions) {
      expect(screen.getByText(line)).toBeInTheDocument();
    }
    expect(screen.getByText(/643,3 M/i)).toBeInTheDocument();
    expect(screen.getByText(/34\.091/i)).toBeInTheDocument();
    expect(screen.getByText(/122,6 M/i)).toBeInTheDocument();
    expect(screen.getByText(/están exentos de recargo/i)).toBeInTheDocument();
    expect(screen.getAllByText(/PREPAGO/i).length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText(/Agua útil preservada/i)).toBeInTheDocument();
    expect(screen.getByText(/293\.942 m³/i)).toBeInTheDocument();
    expect(screen.getByText(/682,9 tCO₂eq/i)).toBeInTheDocument();
  });

  it("displays both personal 24h peak and SIN peak window inside HourlyCurveChart", () => {
    const household = buildHousehold24hCreg();
    render(
      <MotionProviders>
        <HourlyCurveChart household={household} />
      </MotionProviders>,
    );

    expect(screen.getByText(/Pico personal 24h: 14:00 \(1,45 kW\) · Diurno/i)).toBeInTheDocument();
    expect(screen.getByText(/Ventana punta 18:00–21:00/i)).toBeInTheDocument();
  });

  it("renders CREG 101 120 goal banner and bridges interactive NILM Capa 2 chip to ReliefPlanSimulator", async () => {
    const user = userEvent.setup();
    const household = buildHousehold24hCreg();

    vi.spyOn(apiClient, "simulateHousehold").mockResolvedValue({
      household_id: household.household_id,
      selected_offer_ids: ["eficiencia_profunda"],
      saving_kwh_month: 26.5,
      saving_cop_month: 21200,
      new_estimated_bill_cop: 258800,
      peak_reduction_kw: 0.28,
      collective_mw_if_adopted: 21.0,
      projected_ice_score: 64.5,
      projected_delinquency_probability: 0.54,
    });
    vi.spyOn(apiClient, "explainHousehold").mockResolvedValue({
      household_id: household.household_id,
      question_key: "why_ice",
      headline: "Explicación local",
      explanation: "Pico personal a las 14:00 fuera de punta SIN.",
      key_numbers: { pico_personal_hora: "14:00" },
    });

    renderInApp(
      <HouseholdDetailRoute loaderData={household} params={{ id: "H15" }} matches={[] as never} />,
      "/hogar/H15",
    );

    expect(screen.getByText(/Meta CREG 101 120 \(2026\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Banda >110% · Riesgo de recargo/i)).toBeInTheDocument();
    expect(screen.getByText(/9,20 kWh\/día/i)).toBeInTheDocument();
    expect(screen.getByText(/11,67 kWh\/día \(126,8%\)/i)).toBeInTheDocument();
    expect(screen.getByText(/74,1 kWh\/mes/i)).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /Usos Finales \(2 Capas\)/i }));
    const jumpChip = await screen.findByRole("button", {
      name: /Activa oferta EPM: Gestión de ducha eléctrica/i,
    });
    await user.click(jumpChip);

    await waitFor(() => {
      expect(
        screen.getByText("Señal NILM: Ducha eléctrica / picos térmicos cortos"),
      ).toBeInTheDocument();
    });

    expect(screen.getByRole("button", { name: /Activar solo inversión \$0/i })).toBeInTheDocument();
    expect(screen.getByText(/Inversión \$0 · Retorno inmediato/i)).toBeInTheDocument();
    const pushPreview = screen.getByLabelText(/Vista previa de notificación App EPM/i);
    expect(pushPreview).toHaveClass("no-print");
    expect(pushPreview).toHaveTextContent(/Evita recargo CREG antes de las 14:00/i);
  });
});
