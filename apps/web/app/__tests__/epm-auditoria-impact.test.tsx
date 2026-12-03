import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { MotionProviders } from "~/components/MotionProviders";
import { TechnicalGuideModal } from "~/components/TechnicalGuideModal";
import { AppStateProvider } from "~/context/AppStateContext";
import type { DataStatusResponse, PortfolioSummaryResponse } from "~/lib/api/client";
import EpmIndexRoute from "~/routes/epm._index";
import EpmAuditoriaRoute from "~/routes/epm.auditoria";

function buildMockStatus(): DataStatusResponse {
  return {
    dataset_mode: "epm_real",
    default_household_id: "H15",
    total_households: 22,
    sufficient_households: 22,
    insufficient_households: 0,
    temporal_coverage_days: 543,
    active_subindices: ["curva_punta", "estabilidad", "carga_base", "calidad_electrica"],
    has_power_quality: true,
    peer_stratification_used: false,
    has_notifications: false,
    active_k: 3,
    sensitivity: [
      { scheme: "Base (Experto)", spearman_rho: 1.0, mean_rank_shift: 0.0, top_20_agreement: 1.0 },
      { scheme: "Pesos iguales", spearman_rho: 0.89, mean_rank_shift: 2.1, top_20_agreement: 0.75 },
    ],
    silhouette_rows: [
      { segment: "eficiente_estable", label: "Eficiente estable", count: 10, silhouette: 0.31 },
      { segment: "pico_nocturno", label: "Pico nocturno marcado", count: 6, silhouette: 0.25 },
      { segment: "carga_base_elevada", label: "Carga base elevada", count: 6, silhouette: 0.22 },
    ],
    silhouette_sweep: { "k=3": 0.26, "k=4": 0.21, "k=5": 0.18 },
    payment_model: {
      supervised_model_used: true,
      model_name: "HistGradientBoostingClassifier",
      model_mode: "panel_oof_groupkfold",
      cv_folds: 5,
      positive_rate: 0.38,
      roc_auc: 0.85,
      pr_auc: 0.79,
      brier_score: 0.14,
      target_definition: "days_overdue > 5 con madurez de vencimiento y cruce dias_mora.csv",
      cancelada_policy: "Regla híbrida: excluye 22 sin pago y 2 con hermana; retiene 3 pagadas.",
      mora_cop_at_risk: 1450000,
      top_features: [
        { feature: "bill_amount_cop", label: "Monto de factura", importance: 0.42 },
      ],
      model_benchmark: [
        {
          model_name: "HistGradientBoostingClassifier",
          roc_auc: 0.85,
          pr_auc: 0.79,
          brier_score: 0.14,
          selected: true,
        },
        {
          model_name: "LogisticRegression",
          roc_auc: 0.79,
          pr_auc: 0.71,
          brier_score: 0.18,
          selected: false,
        },
      ],
    },
    avg_nilm_coherence: 0.81,
    correlations: [
      {
        key: "peak_vs_ice",
        category: "consumo_hora",
        var_x: "peak_share",
        var_x_label: "Consumo en punta (%)",
        var_y: "ice_score",
        var_y_label: "ICE (0–100)",
        method: "spearman",
        coefficient: -0.62,
        p_value: 0.002,
        q_value: 0.008,
        strength: "fuerte",
        direction: "negativa",
        sample_size: 22,
        headline: "Mayor consumo en punta reduce el ICE",
        interpretation: "Penaliza el desempeño relativo.",
      },
    ],
    key_findings: [
      {
        key: "hourly_peak_concentration",
        dimension: "hora",
        headline: "Hora crítica a las 20:00",
        detail: "1.200 kWh/mes expuestos en punta.",
        metric_label: "Relación pico / valle",
        metric_value: "2.3x",
      },
      {
        key: "axis_separation_summary",
        dimension: "mora_riesgo",
        headline: "Ejes ICE y Riesgo Tarifario auditados por separado (ρ = -0.10)",
        detail:
          "El índice de comportamiento eléctrico (ICE) y la exposición tarifaria se calculan en ejes independientes.",
        metric_label: "Spearman ICE vs. Riesgo",
        metric_value: "-0.10",
      },
    ],
    billing_status_audit: {
      policy: "hybrid_cancelada_v1",
      raw_rows: 345,
      retained_rows: 321,
      excluded_rows: 24,
      pagada_rows: 268,
      pendiente_rows: 50,
      cancelada_raw_rows: 27,
      cancelada_unpaid_excluded: 22,
      cancelada_paid_with_sibling_excluded: 2,
      cancelada_paid_retained: 3,
      billing_period_min: "2025-05-13",
      billing_period_max: "2026-09-11",
    },
    billing_ami_reconciliation: {
      cycles_compared: 300,
      median_ratio: 1.02,
      p25_ratio: 0.96,
      p75_ratio: 1.07,
      mean_abs_diff_pct: 5.8,
      note: "Conciliación kWh facturados vs. AMI dentro de tolerancia.",
    },
    pillar_impact_matrix: [
      {
        pillar: "1. ICE y desempeño 24h",
        finding: "Picos personales fuera de 18–21h",
        decision: "Evaluar ventana móvil 3h + punta SIN",
        energy_impact: "340 kWh/mes desplazables",
        money_impact_cop: "$ 261.800 COP/mes",
      },
      {
        pillar: "2. Riesgo y CREG 101 120",
        finding: "3 hogares sobre banda >110%",
        decision: "Alertas preventivas sin castigar ICE",
        energy_impact: "110 kWh/mes excedente",
        money_impact_cop: "$ 127.050 COP/mes",
      },
    ],
    external_references: [
      {
        decision_area: "Meta individual El Niño",
        entity: "CREG",
        document: "Resolución CREG 101 120 de 2026",
        source_domain: "creg.gov.co",
        year: "2026",
        consulted_at: "2026-12-02",
        justification: "Define bandas <90%, 90-110% y >110%.",
      },
    ],
    assumptions: ["Cohorte real EPM n=22 sin estrato por privacidad."],
    generated_at: "2026-12-02T17:00:00Z",
  };
}

function buildMockPortfolio(status: DataStatusResponse): PortfolioSummaryResponse {
  return {
    dataset_mode: "epm_real",
    total_households: 22,
    avg_ice: 54.2,
    avg_monthly_kwh: 152.0,
    high_risk_households: 6,
    creg_surcharge_risk_households: 3,
    total_potential_saving_cop_month: 890000,
    ice_histogram: [
      { bin_label: "0-20", min_ice: 0, max_ice: 20, count: 1 },
      { bin_label: "20-40", min_ice: 20, max_ice: 40, count: 5 },
      { bin_label: "40-60", min_ice: 40, max_ice: 60, count: 9 },
      { bin_label: "60-80", min_ice: 60, max_ice: 80, count: 5 },
      { bin_label: "80-100", min_ice: 80, max_ice: 100, count: 2 },
    ],
    tariff_risk_distribution: [
      { risk_level: "alto", count: 6, share_pct: 27.3 },
      { risk_level: "medio", count: 8, share_pct: 36.4 },
      { risk_level: "bajo", count: 8, share_pct: 36.4 },
    ],
    segments: [
      {
        segment: "eficiente_estable",
        label: "Eficiente estable",
        households_count: 10,
        avg_ice: 64.7,
        avg_monthly_kwh: 175,
        share_pct: 45.5,
        potential_saving_kwh_month: 210,
        potential_saving_cop_month: 350000,
      },
      {
        segment: "pico_nocturno",
        label: "Pico nocturno marcado",
        households_count: 6,
        avg_ice: 56.2,
        avg_monthly_kwh: 142,
        share_pct: 27.3,
        potential_saving_kwh_month: 185,
        potential_saving_cop_month: 310000,
      },
      {
        segment: "carga_base_elevada",
        label: "Carga base elevada",
        households_count: 6,
        avg_ice: 41.8,
        avg_monthly_kwh: 115,
        share_pct: 27.3,
        potential_saving_kwh_month: 140,
        potential_saving_cop_month: 230000,
      },
    ],
    pillar_impact_matrix: status.pillar_impact_matrix ?? [],
  };
}

describe("EQ-28 Block A audit, CREG 101 120 and 5-pillar impact UI", () => {
  it("EpmAuditoriaRoute shows Spanish panel_oof_groupkfold label, dynamic active_k, hides Notificaciones when absent, and renders billing audit & references", async () => {
    const user = userEvent.setup();
    const status = buildMockStatus();
    const router = createMemoryRouter(
      [
        {
          path: "/epm/auditoria",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={status}>
                <EpmAuditoriaRoute loaderData={status} params={{}} matches={[] as never} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/epm/auditoria"] },
    );

    render(<RouterProvider router={router} />);

    // 1. Model mode Spanish label (never raw panel_oof_groupkfold)
    expect(screen.getByText(/Panel OOF GroupKFold \(sin fuga\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/^panel_oof_groupkfold$/i)).not.toBeInTheDocument();

    // 2. Billing Audit & Reconciliation card visible
    expect(screen.getByText(/Auditoría de Facturación y Homologación/i)).toBeInTheDocument();
    expect(screen.getByText(/22 excluidas sin pago/i)).toBeInTheDocument();
    expect(screen.getByText(/1,02/)).toBeInTheDocument();

    // 3. Sensibilidad y Silhouette merged into Modelos y Coherencia (no standalone tab)
    expect(screen.queryByRole("tab", { name: /Sensibilidad y Silhouette/i })).not.toBeInTheDocument();
    expect(screen.getByText(/Global \(k=3\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/Global \(k=4\)/i)).not.toBeInTheDocument();

    // 4. Correlations tab: Notificaciones pill hidden when has_notifications=false & ICE text normalized
    await user.click(screen.getByRole("tab", { name: /Correlaciones/i }));
    expect(screen.queryByRole("button", { name: "Notificaciones" })).not.toBeInTheDocument();
    expect(screen.getByText(/comportamiento energético \(ICE\)/i)).toBeInTheDocument();
    expect(screen.queryByText(/comportamiento eléctrico \(ICE\)/i)).not.toBeInTheDocument();

    // 5. Supuestos tab: collapsible Fuentes Regulatorias y Sectoriales (2022–2026)
    await user.click(screen.getByRole("tab", { name: /Supuestos/i }));
    expect(
      screen.getByText(/Fuentes Regulatorias y Sectoriales \(2022–2026\)/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/Resolución CREG 101 120 de 2026/i)).toBeInTheDocument();

    // 6. Escalabilidad y Fase 2 tab: Piloto M&V IPMVP + Copiloto IA On-Premise
    await user.click(screen.getByRole("tab", { name: /Escalabilidad y Fase 2/i }));
    expect(screen.getByText(/Piloto Causal M&V \(IPMVP Opción C \/ RCT \+ DiD\)/i)).toBeInTheDocument();
    expect(screen.getByText(/110 hogares/i)).toBeInTheDocument();
    expect(screen.getByText(/170 hogares/i)).toBeInTheDocument();
    expect(screen.getByText(/432 hogares/i)).toBeInTheDocument();
    expect(screen.getByText(/Fase 2: Copiloto IA On-Premise sobre OpenAPI/i)).toBeInTheDocument();
  });

  it("EpmIndexRoute renders CREG 101 120 KPI, segment COP savings, and 5-pillar impact matrix", () => {
    const status = buildMockStatus();
    const summary = buildMockPortfolio(status);
    const router = createMemoryRouter(
      [
        {
          path: "/epm",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={status}>
                <EpmIndexRoute loaderData={summary} params={{}} matches={[] as never} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/epm"] },
    );

    render(<RouterProvider router={router} />);

    expect(screen.getByText(/CREG 101 120 \(recargo\)/i)).toBeInTheDocument();
    expect(screen.getByText(/3 hogares en banda >110%/i)).toBeInTheDocument();
    expect(screen.getByText(/Matriz de Impacto por Pilar/i)).toBeInTheDocument();
    expect(screen.getByText(/1\. ICE y desempeño 24h/i)).toBeInTheDocument();
    expect(screen.getByText(/350\.000/)).toBeInTheDocument();
  });

  it("TechnicalGuideModal documents privacy omissions (estrato, ubicación, notificaciones), 24h spectrum, and 2022–2026 sources", () => {
    const status = buildMockStatus();
    const router = createMemoryRouter(
      [
        {
          path: "/",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={status}>
                <TechnicalGuideModal open={true} onClose={() => {}} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/"] },
    );

    render(<RouterProvider router={router} />);

    expect(screen.getByText(/estrato, ubicación, tipo de vivienda y notificaciones/i)).toBeInTheDocument();
    expect(screen.getByText(/espectro horario 24h completo/i)).toBeInTheDocument();
    expect(screen.getByText(/Resolución CREG 101 120 de 2026/i)).toBeInTheDocument();
  });
});
