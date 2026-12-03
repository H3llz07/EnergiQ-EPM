import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { MotionProviders } from "~/components/MotionProviders";
import { AppStateProvider } from "~/context/AppStateContext";
import {
  apiClient,
  type DataStatusResponse,
  type HouseholdListResponse,
} from "~/lib/api/client";
import EpmClientesRoute from "~/routes/epm.clientes";

function mockStatus(): DataStatusResponse {
  return {
    dataset_mode: "epm_real",
    default_household_id: "H16",
    total_households: 22,
    sufficient_households: 22,
    insufficient_households: 0,
    temporal_coverage_days: 543,
    active_subindices: ["curva_punta", "estabilidad", "carga_base"],
    has_power_quality: true,
    has_notifications: false,
    active_k: 3,
    peer_stratification_used: false,
    sensitivity: [],
    silhouette_rows: [],
    avg_nilm_coherence: 0.84,
    correlations: [],
    key_findings: [],
    assumptions: ["Cohorte real EPM"],
    generated_at: "2026-12-02T22:00:00Z",
  };
}

function mockHouseholdsList(): HouseholdListResponse {
  return {
    dataset_mode: "epm_real",
    total: 2,
    page: 1,
    page_size: 20,
    items: [
      {
        household_id: "H16",
        segment: "carga_base_elevada",
        segment_label: "Carga base elevada",
        ice_score: 49.16,
        tariff_risk_score: 74.0,
        tariff_risk_level: "alto",
        monthly_kwh: 290,
        potential_saving_kwh: 32,
        potential_saving_cop: 25000,
        coverage_status: "sufficient",
        personal_peak_hour: 21,
        creg_band: "recargo_gt_110",
        top_offer_id: "PREPAGO",
        top_offer_title: "Energía prepago",
        top_offer_cost_cop: 0,
        top_offer_payback_months: 0,
        zero_cost_offers_count: 2,
        zero_cost_saving_cop_month: 25000,
      },
      {
        household_id: "H12",
        segment: "eficiente_estable",
        segment_label: "Eficiente estable",
        ice_score: 64.79,
        tariff_risk_score: 21.0,
        tariff_risk_level: "bajo",
        monthly_kwh: 240,
        potential_saving_kwh: 40,
        potential_saving_cop: 31000,
        coverage_status: "sufficient",
        personal_peak_hour: 11,
        creg_band: "neutral_90_110",
        top_offer_id: "SOLAR",
        top_offer_title: "Solar",
        top_offer_cost_cop: 4500000,
        top_offer_payback_months: 146,
        zero_cost_offers_count: 0,
        zero_cost_saving_cop_month: 0,
      },
    ],
  };
}

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Campaign Studio & Financial Lens in /epm/clientes", () => {
  it("renders $0 and CREG quick filters, payback badges, and opens CampaignStudioModal with CSV download", async () => {
    const user = userEvent.setup();
    const list = mockHouseholdsList();
    const status = mockStatus();

    vi.spyOn(apiClient, "getPortfolioCampaign").mockResolvedValue({
      dataset_mode: "epm_real",
      total_households: 2,
      zero_cost_households: 1,
      creg_surcharge_households: 1,
      total_expected_saving_kwh_month: 72,
      total_expected_saving_cop_month: 56000,
      send_hour_distribution: [
        { hour: 10, hour_label: "10:00", count: 1 },
        { hour: 20, hour_label: "20:00", count: 1 },
      ],
      items: [
        {
          household_id: "H16",
          segment_label: "Carga base elevada",
          priority_tier: "critica_creg",
          creg_band: "recargo_gt_110",
          tariff_risk_level: "alto",
          personal_peak_hour: 21,
          optimal_send_hour: 20,
          send_window_label: "20:00 (1h antes de pico 21:00)",
          offer_id: "PREPAGO",
          offer_title: "Energía prepago",
          estimated_cost_cop: 0,
          payback_months: 0,
          expected_saving_kwh_month: 32,
          expected_saving_cop_month: 25000,
          push_title: "Alerta CREG 101 120: evita recargo antes de las 21:00",
          push_body: "Tu consumo está en 121% de tu meta diaria.",
        },
      ],
    });

    const router = createMemoryRouter(
      [
        {
          path: "/epm/clientes",
          element: (
            <MotionProviders>
              <AppStateProvider initialDataStatus={status}>
                <EpmClientesRoute loaderData={list} params={{}} matches={[] as never} />
              </AppStateProvider>
            </MotionProviders>
          ),
        },
      ],
      { initialEntries: ["/epm/clientes"] },
    );

    render(<RouterProvider router={router} />);

    expect(screen.getByRole("button", { name: /Solo inversión \$0 \(Quick Wins\)/i })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Recargo CREG >110%/i })).toBeInTheDocument();
    expect(screen.getByText(/Inversión \$0 · Inmediato/i)).toBeInTheDocument();
    expect(screen.getByText(/Payback ≈ 146 meses/i)).toBeInTheDocument();
    expect(screen.getByText(/Pico 21:00/i)).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: /Estudio de Campaña App EPM/i }));

    await waitFor(() => {
      expect(screen.getByRole("dialog")).toBeInTheDocument();
    });
    expect(screen.getByText(/20:00 \(1h antes de pico 21:00\)/i)).toBeInTheDocument();
    expect(
      screen.getByText(/Alerta CREG 101 120: evita recargo antes de las 21:00/i),
    ).toBeInTheDocument();
    const csvLink = screen.getByRole("link", { name: /Descargar campaña \(CSV\)/i });
    expect(csvLink).toHaveAttribute("download", "campana_notificaciones_app.csv");
  });
});
