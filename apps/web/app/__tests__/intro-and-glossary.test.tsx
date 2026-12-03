import { render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { createMemoryRouter, RouterProvider } from "react-router";
import { afterEach, describe, expect, it, vi } from "vitest";
import { BrandLogo } from "~/components/BrandLogo";
import { EnergyGridIntro } from "~/components/EnergyGridIntro";
import {
  ConceptHintButton,
  SectionGlossaryTrigger,
} from "~/components/ConceptGlossary";
import { MotionProviders } from "~/components/MotionProviders";
import { AppStateProvider } from "~/context/AppStateContext";
import type { DataStatusResponse } from "~/lib/api/client";
import {
  GLOSSARY_CONCEPTS,
  GLOSSARY_SECTIONS,
  getConceptsForSection,
  type GlossarySectionId,
} from "~/lib/glossary";
import EpmAuditoriaRoute from "~/routes/epm.auditoria";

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
        q_value: 0.0004,
        strength: "fuerte",
        direction: "negativa",
        sample_size: 480,
        headline: "Mayor consumo en punta reduce el ICE (ρ = -0.68)",
        interpretation:
          "Concentrar energía entre 18:00 y 21:00 penaliza el desempeño relativo frente a pares.",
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
    ],
    assumptions: ["Tarifa de referencia 890 COP/kWh"],
    generated_at: "2026-11-30T20:00:00Z",
  };
}

function renderWithAppState(ui: React.ReactElement, initialEntry = "/") {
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

describe("Entry Animation (Proposal C) & Per-Section Concept Dictionary", () => {
  it("EnergyGridIntro renders Proposal C fullscreen radar, respects prefers-reduced-motion, and dismisses on Saltar/Escape", async () => {
    const user = userEvent.setup();
    const originalMatchMedia = window.matchMedia;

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

    const dialog = screen.getByRole("dialog", { name: /Secuencia de inicio/i });
    expect(dialog).toBeInTheDocument();
    expect(dialog).toHaveClass("no-print");
    expect(dialog).not.toHaveClass("epm-iris-mask");
    expect(dialog.style.maskImage).toBe("");
    expect(within(dialog).getByText("Grupo EPM")).toBeInTheDocument();
    expect(within(dialog).queryByText(/Red AMI Activa/i)).not.toBeInTheDocument();
    const brandHeading = within(dialog).getByText(
      (_, node) => node?.tagName === "P" && node?.textContent === "EnergiQ",
    );
    expect(brandHeading).toHaveClass("leading-[1.16]");
    expect(brandHeading.parentElement).not.toHaveClass("overflow-hidden");
    expect(within(dialog).getByText("Del Medidor a la Acción")).toBeInTheDocument();
    expect(within(dialog).queryByText(/100% Local/i)).not.toBeInTheDocument();
    const svg = dialog.querySelector("svg[viewBox='0 0 600 336']");
    expect(svg).not.toBeNull();
    expect(svg?.querySelectorAll("path").length).toBe(3);
    expect(svg?.querySelector("filter#epmIntroGlow")?.getAttribute("filterUnits")).toBe(
      "userSpaceOnUse",
    );
    expect(svg?.querySelectorAll(".epm-svg-origin-center").length).toBeGreaterThanOrEqual(2);

    await user.click(within(dialog).getByRole("button", { name: /Saltar/i }));
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /Secuencia de inicio/i })).not.toBeInTheDocument();
    });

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

  it("glossary.ts provides >= 3 two-level concepts per section and honors EnergiQ invariants", () => {
    const sectionIds = Object.keys(GLOSSARY_SECTIONS) as GlossarySectionId[];
    expect(sectionIds).toHaveLength(10);

    for (const sectionId of sectionIds) {
      const items = getConceptsForSection(sectionId);
      expect(items.length).toBeGreaterThanOrEqual(3);
      for (const item of items) {
        expect(item.term.trim().length).toBeGreaterThan(0);
        expect(item.shortLabel.trim().length).toBeGreaterThan(0);
        expect(item.metricBadge.trim().length).toBeGreaterThan(0);
        expect(item.summary.trim().length).toBeGreaterThan(0);
        expect(item.rule.trim().length).toBeGreaterThan(0);
      }
    }

    const ice = GLOSSARY_CONCEPTS.find((c) => c.id === "ice");
    expect(ice?.term).toMatch(/Índice de Comportamiento Energético/i);

    const layer2 = GLOSSARY_CONCEPTS.find((c) => c.id === "layer2_nilm");
    expect(layer2?.summary + " " + layer2?.rule).toMatch(/Estimación orientativa sin submedición/i);
  });

  it("SectionGlossaryTrigger opens ConceptGlossaryDrawer scoped to section, supports search and All toggle, and closes on Escape", async () => {
    const user = userEvent.setup();
    renderWithAppState(<SectionGlossaryTrigger sectionId="epm_overview" />);

    const trigger = screen.getByRole("button", { name: /Diccionario de esta sección/i });
    expect(trigger).toHaveClass("no-print");
    await user.click(trigger);

    const drawer = await screen.findByRole("dialog", { name: /Diccionario de conceptos/i });
    expect(drawer).toHaveClass("no-print");
    expect(drawer).toHaveAttribute("data-lenis-prevent");
    expect(drawer).toHaveAttribute("data-lenis-prevent-wheel");
    expect(drawer).toHaveAttribute("data-lenis-prevent-touch");

    const scrollContainer = within(drawer).getByTestId("glossary-scroll-container");
    expect(scrollContainer).toHaveAttribute("data-lenis-prevent");
    expect(scrollContainer).toHaveAttribute("data-lenis-prevent-wheel");
    expect(scrollContainer).toHaveAttribute("data-lenis-prevent-touch");
    expect(scrollContainer).toHaveClass("overflow-y-auto", "min-h-0", "overscroll-contain");
    expect(within(drawer).getByText(/Resumen Ejecutivo/i)).toBeInTheDocument();

    const searchInput = within(drawer).getByRole("searchbox");
    await user.type(searchInput, "CREG");
    expect(within(drawer).getByRole("heading", { name: /CREG 101 120/i })).toBeInTheDocument();

    await user.clear(searchInput);
    await user.click(within(drawer).getByRole("button", { name: /Todo el diccionario/i }));
    expect(within(drawer).getByRole("heading", { name: /BH-FDR/i })).toBeInTheDocument();

    await user.keyboard("{Escape}");
    await waitFor(() => {
      expect(screen.queryByRole("dialog", { name: /Diccionario de conceptos/i })).not.toBeInTheDocument();
    });
  });

  it("ConceptHintButton toggles print-safe inline card and bridges to ConceptGlossaryDrawer", async () => {
    const user = userEvent.setup();
    renderWithAppState(<ConceptHintButton conceptId="ice" sectionId="epm_overview" />);

    const hintBtn = screen.getByRole("button", { name: /Definición de ICE/i });
    expect(hintBtn).toHaveClass("no-print");
    await user.click(hintBtn);

    const region = screen.getByRole("region", { name: /Índice de Comportamiento Energético/i });
    expect(region).toHaveClass("no-print");
    expect(within(region).getByText(/En simple/i)).toBeInTheDocument();
    expect(within(region).getByText(/Cómo leerlo/i)).toBeInTheDocument();

    await user.click(within(region).getByRole("button", { name: /Ver en diccionario de la sección/i }));
    const drawer = await screen.findByRole("dialog", { name: /Diccionario de conceptos/i });
    expect(within(drawer).getByText(/Índice de Comportamiento Energético/i)).toBeInTheDocument();
  });

  it("EpmAuditoriaRoute updates SectionGlossaryTrigger context when switching tabs", async () => {
    const user = userEvent.setup();
    const status = mockDataStatus();
    renderWithAppState(
      <EpmAuditoriaRoute loaderData={status} params={{}} matches={[] as never} />,
      "/epm/auditoria",
    );

    const modelsCount = getConceptsForSection("auditoria_modelos").length;
    expect(
      screen.getByRole("button", { name: new RegExp(`Diccionario de esta sección \\(${modelsCount}\\)`, "i") }),
    ).toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: /Correlaciones y Hallazgos/i }));

    const corrCount = getConceptsForSection("auditoria_correlaciones").length;
    const corrTrigger = screen.getByRole("button", {
      name: new RegExp(`Diccionario de esta sección \\(${corrCount}\\)`, "i"),
    });
    await user.click(corrTrigger);

    const drawer = await screen.findByRole("dialog", { name: /Diccionario de conceptos/i });
    expect(within(drawer).getByRole("heading", { name: /Spearman/i })).toBeInTheDocument();
    expect(within(drawer).getByRole("heading", { name: /BH-FDR/i })).toBeInTheDocument();
  });

  it("BrandLogo renders official EPM lockup by default and compact EnergiQ emblem when collapsed", () => {
    const { container, rerender } = render(<BrandLogo />);
    expect(
      container.querySelector("svg[viewBox='0 0 94 41.578']"),
    ).not.toBeNull();
    expect(
      screen.getByText((_, node) => node?.tagName === "SPAN" && node?.textContent === "EnergiQ"),
    ).toBeInTheDocument();
    expect(screen.getByText("Del Medidor a la Acción")).toBeInTheDocument();

    rerender(<BrandLogo size="sm" />);
    expect(
      container.querySelector("svg[viewBox='0 0 94 41.578']"),
    ).toHaveClass("h-[25px]");

    rerender(<BrandLogo compact />);
    expect(
      container.querySelector("svg[viewBox='0 0 94 41.578']"),
    ).toBeNull();
    expect(container.querySelector("svg[viewBox='0 0 32 32']")).not.toBeNull();
    expect(screen.queryByText("Del Medidor a la Acción")).not.toBeInTheDocument();
  });
});
