import { render, screen } from "@testing-library/react";
import { createMemoryRouter, RouterProvider } from "react-router";
import { describe, expect, it } from "vitest";
import { MotionProviders } from "~/components/MotionProviders";
import { AppStateProvider } from "~/context/AppStateContext";
import type { PortfolioSummaryResponse } from "~/lib/api/client";
import EpmIndexRoute from "~/routes/epm._index";

function buildSummary(segmentCount: 3 | 4): PortfolioSummaryResponse {
  const baseSegments = [
    {
      segment: "eficiente_estable",
      label: "Eficiente estable",
      households_count: 10,
      avg_ice: 64.7,
      avg_monthly_kwh: 175,
      share_pct: 45.5,
      potential_saving_kwh_month: 12.5,
      potential_saving_cop_month: 11000,
    },
    {
      segment: "pico_nocturno",
      label: "Pico nocturno marcado",
      households_count: 6,
      avg_ice: 56.2,
      avg_monthly_kwh: 142,
      share_pct: 27.3,
      potential_saving_kwh_month: 18.2,
      potential_saving_cop_month: 16000,
    },
    {
      segment: "carga_base_elevada",
      label: "Carga base elevada",
      households_count: 6,
      avg_ice: 41.8,
      avg_monthly_kwh: 115,
      share_pct: 27.3,
      potential_saving_kwh_month: 21.0,
      potential_saving_cop_month: 18500,
    },
  ];

  const segments =
    segmentCount === 4
      ? [
          ...baseSegments,
          {
            segment: "consumo_irregular",
            label: "Consumo irregular",
            households_count: 18,
            avg_ice: 38.4,
            avg_monthly_kwh: 160,
            share_pct: 15.0,
            potential_saving_kwh_month: 24.0,
            potential_saving_cop_month: 21000,
          },
        ]
      : baseSegments;

  return {
    dataset_mode: segmentCount === 3 ? "epm_real" : "synthetic_demo",
    total_households: segmentCount === 3 ? 22 : 120,
    avg_ice: 56.1,
    avg_monthly_kwh: 149.4,
    high_risk_households: 6,
    creg_surcharge_risk_households: segmentCount === 3 ? 3 : 14,
    total_potential_saving_cop_month: 850000,
    ice_histogram: [
      { bin_label: "0-20", min_ice: 0, max_ice: 20, count: 1 },
      { bin_label: "20-40", min_ice: 20, max_ice: 40, count: 5 },
      { bin_label: "40-60", min_ice: 40, max_ice: 60, count: 8 },
      { bin_label: "60-80", min_ice: 60, max_ice: 80, count: 6 },
      { bin_label: "80-100", min_ice: 80, max_ice: 100, count: 2 },
    ],
    tariff_risk_distribution: [
      { risk_level: "alto", count: 6, share_pct: 27.3 },
      { risk_level: "medio", count: 8, share_pct: 36.4 },
      { risk_level: "bajo", count: 8, share_pct: 36.4 },
    ],
    segments,
  };
}

function renderEpmIndex(summary: PortfolioSummaryResponse) {
  const router = createMemoryRouter(
    [
      {
        path: "/epm",
        element: (
          <MotionProviders>
            <AppStateProvider>
              <EpmIndexRoute
                loaderData={summary}
                params={{}}
                matches={[] as never}
              />
            </AppStateProvider>
          </MotionProviders>
        ),
      },
    ],
    { initialEntries: ["/epm"] },
  );
  return render(<RouterProvider router={router} />);
}

describe("EpmIndexRoute segments adaptive grid", () => {
  it("uses xl:grid-cols-3 and explains minimum cluster support when 3 segments are active", () => {
    renderEpmIndex(buildSummary(3));

    const grid = screen.getByTestId("epm-segments-grid");
    expect(grid.className).toContain("xl:grid-cols-3");
    expect(grid.className).not.toContain("xl:grid-cols-4");
    expect(
      screen.getByText(/3 perfiles robustos seleccionados automáticamente/i),
    ).toBeInTheDocument();
    expect(screen.getByText(/soporte mínimo ≥ 3 hogares por clúster/i)).toBeInTheDocument();
  });

  it("uses xl:grid-cols-4 and omits the compact-cohort note when 4 segments are active", () => {
    renderEpmIndex(buildSummary(4));

    const grid = screen.getByTestId("epm-segments-grid");
    expect(grid.className).toContain("xl:grid-cols-4");
    expect(grid.className).not.toContain("xl:grid-cols-3");
    expect(
      screen.queryByText(/perfiles robustos seleccionados automáticamente/i),
    ).not.toBeInTheDocument();
  });
});
