import { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Database,
  GitCompareArrows,
  Layers,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { m } from "motion/react";
import { SPRING_SNAPPY } from "~/lib/motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "~/components/AppShell";
import { SectionTabs, type SectionTabItem } from "~/components/SectionTabs";
import { getSegmentVisual } from "~/config/segments";
import { apiClient, type DataStatusResponse } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE } from "~/lib/chart-helpers";
import { formatDec1, formatDec3, formatInt } from "~/lib/format";
import type { Route } from "./+types/epm.auditoria";

const SUBINDEX_LABELS: Record<string, string> = {
  curva_punta: "Curva y Punta",
  estabilidad: "Estabilidad (MAD)",
  carga_base: "Carga Base Nocturna",
  calidad_electrica: "Calidad Eléctrica",
};

const MODEL_MODE_LABELS: Record<string, string> = {
  prospective_lag: "Validación temporal prospectiva (t-1 → t)",
  cross_sectional_fallback: "Modo transversal (un solo periodo)",
};

const CORRELATION_CATEGORIES = [
  { id: "all", label: "Todas" },
  { id: "consumo_hora", label: "Consumo / Hora" },
  { id: "mora_riesgo", label: "Mora y Riesgo" },
  { id: "senales_nilm", label: "Señales NILM" },
  { id: "notificaciones", label: "Notificaciones" },
] as const;

const DIMENSION_LABELS: Record<string, string> = {
  hora: "Perfil horario",
  segmento: "Brecha entre segmentos",
  notificaciones: "Notificaciones",
  mora_riesgo: "Separación de ejes",
};

const STRENGTH_BADGES: Record<string, { label: string; className: string }> = {
  fuerte: {
    label: "Fuerte",
    className: "bg-epm-tint border-[#CBE5D6] text-epm-deep",
  },
  moderada: {
    label: "Moderada",
    className: "bg-risk-medium-bg border-risk-medium-border text-risk-medium",
  },
  debil: {
    label: "Débil",
    className: "bg-subtle border-border-epm text-ink-muted",
  },
  nula: {
    label: "Independiente",
    className: "bg-canvas border-border-epm text-ink-muted",
  },
};

function evaluateSpearmanStability(minRho: number | null): {
  label: string;
  tone: "stable" | "moderate" | "sensitive";
} {
  if (minRho === null) {
    return { label: "Sin pruebas de sensibilidad", tone: "moderate" };
  }
  if (minRho >= 0.9) {
    return {
      label: `Ranking estable (ρ mín = ${formatDec3(minRho)})`,
      tone: "stable",
    };
  }
  if (minRho >= 0.8) {
    return {
      label: `Sensibilidad moderada (ρ mín = ${formatDec3(minRho)})`,
      tone: "moderate",
    };
  }
  return {
    label: `Alta sensibilidad a pesos (ρ mín = ${formatDec3(minRho)})`,
    tone: "sensitive",
  };
}

export async function clientLoader({
  request,
}: Route.ClientLoaderArgs): Promise<DataStatusResponse> {
  return apiClient.getDataStatus(request.signal);
}

export function ErrorBoundary({ error }: Route.ErrorBoundaryProps) {
  const message =
    error instanceof Error
      ? error.message
      : "No se encontró audit_metrics.json en data/processed/.";
  return (
    <AppShell
      title="Auditoría Metodológica y Calidad AMI"
      subtitle="Trazabilidad estadística del ICE, estabilidad de pesos (Spearman ρ), cohesión Silhouette y salud de pago"
    >
      <section
        role="alert"
        className="rounded-2xl border border-risk-high-border bg-risk-high-bg p-6 space-y-2"
      >
        <h2 className="text-base font-bold text-risk-high">
          Auditoría metodológica no disponible
        </h2>
        <p className="text-sm text-ink-muted">{message}</p>
      </section>
    </AppShell>
  );
}

export default function EpmAuditoriaRoute({ loaderData }: Route.ComponentProps) {
  const status = loaderData;
  const [activeTab, setActiveTab] = useState<string>("modelos");
  const [selectedCategory, setSelectedCategory] = useState<string>("all");

  const minSpearmanRho = useMemo<number | null>(() => {
    if (status.sensitivity.length === 0) return null;
    return Math.min(...status.sensitivity.map((row) => row.spearman_rho));
  }, [status.sensitivity]);

  const stabilityBadge = evaluateSpearmanStability(minSpearmanRho);

  const weightedGlobalSilhouette = useMemo<number>(() => {
    if (status.silhouette_rows.length === 0) return 0;
    const totalCount = status.silhouette_rows.reduce((acc, r) => acc + r.count, 0);
    if (totalCount === 0) return 0;
    const weighted = status.silhouette_rows.reduce(
      (acc, r) => acc + r.silhouette * r.count,
      0,
    );
    return weighted / totalCount;
  }, [status.silhouette_rows]);

  const paymentModel = status.payment_model ?? null;
  const maxFeatureImportance = useMemo(() => {
    const feats = paymentModel?.top_features ?? [];
    if (feats.length === 0) return 1;
    return Math.max(...feats.map((f) => Math.abs(f.importance)), 0.01);
  }, [paymentModel]);

  const sweepEntries = Object.entries(status.silhouette_sweep ?? {});
  const correlations = useMemo(() => status.correlations ?? [], [status.correlations]);
  const keyFindings = status.key_findings ?? [];
  const filteredCorrelations = useMemo(() => {
    if (selectedCategory === "all") return correlations;
    return correlations.filter((item) => item.category === selectedCategory);
  }, [correlations, selectedCategory]);

  return (
    <AppShell
      title="Auditoría Metodológica y Calidad AMI"
      subtitle="Trazabilidad estadística del ICE, estabilidad de pesos (Spearman ρ), cohesión Silhouette y modelo supervisado de mora"
    >
      <section
        aria-label="Indicadores de calidad de datos AMI"
        className="rounded-2xl border border-border-epm bg-surface shadow-[var(--shadow-card)] overflow-hidden"
      >
        <dl className="grid sm:grid-cols-3 divide-y sm:divide-y-0 sm:divide-x divide-border-epm">
          <div className="p-5 sm:p-6">
            <dt className="text-xs font-medium text-ink-muted flex items-center gap-1.5">
              <Database className="size-3.5 text-epm-deep" aria-hidden="true" />
              <span>Cobertura temporal AMI</span>
            </dt>
            <dd className="mt-2 flex items-baseline gap-2">
              <span className="text-2xl sm:text-3xl font-bold text-ink tabular-nums">
                {formatInt(status.temporal_coverage_days)} días
              </span>
              <span className="text-xs font-semibold px-2 py-0.5 rounded-full bg-subtle text-epm-deep">
                {status.dataset_mode === "epm_real" ? "Dataset real EPM" : "Demo sintética"}
              </span>
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted">Generado: {status.generated_at}</p>
          </div>

          <div className="p-5 sm:p-6">
            <dt className="text-xs font-medium text-ink-muted">
              Subíndices ICE activos ({status.active_subindices.length}/4)
            </dt>
            <dd className="mt-2 flex flex-wrap gap-1.5">
              {status.active_subindices.map((sub) => (
                <span
                  key={sub}
                  className="inline-flex items-center rounded-full bg-epm-tint border border-[#CBE5D6] px-2.5 py-0.5 text-xs font-semibold text-epm-deep"
                >
                  {SUBINDEX_LABELS[sub] ?? sub}
                </span>
              ))}
            </dd>
            <p className="mt-2 text-xs text-ink-muted">
              {status.has_power_quality
                ? "Calidad eléctrica activa (reactiva/voltaje presentes)."
                : "Calidad eléctrica desactivada automáticamente; pesos renormalizados a 1,0."}
              {" · "}
              {status.peer_stratification_used
                ? "Normalización estratificada por estrato."
                : "Normalización sobre portafolio global."}
            </p>
          </div>

          <div className="p-5 sm:p-6">
            <dt className="text-xs font-medium text-ink-muted">
              Hogares suficientes vs. insuficientes
            </dt>
            <dd className="mt-2 flex items-baseline gap-2.5 tabular-nums">
              <span className="text-2xl sm:text-3xl font-bold text-ink">
                {formatInt(status.sufficient_households)}
              </span>
              <span className="text-xs font-semibold text-epm-deep bg-epm-tint px-2 py-0.5 rounded-full">
                suficientes
              </span>
              <span className="text-xs text-ink-muted">
                / {formatInt(status.insufficient_households)} insuficientes
              </span>
            </dd>
            <p className="mt-1.5 text-xs text-ink-muted tabular-nums">
              Total analizado: {formatInt(status.total_households)} medidores (exclusión
              automática si &lt; 72 h o 0,0 kWh).
            </p>
          </div>
        </dl>
      </section>

      <SectionTabs
        ariaLabel="Secciones de auditoría metodológica"
        activeTabId={activeTab}
        onChange={setActiveTab}
        tabs={
          [
            {
              id: "modelos",
              label: "Modelos y Coherencia",
              content: (
                <div className="grid lg:grid-cols-12 gap-5 items-stretch">
                  <section className="lg:col-span-7 rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)]">
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <ShieldCheck className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base sm:text-lg font-bold text-ink">
                            Modelo supervisado de salud de pago
                          </h2>
                        </div>
                        <p className="text-xs text-ink-muted mt-1">
                          {paymentModel
                            ? `${paymentModel.model_name} · ${MODEL_MODE_LABELS[paymentModel.model_mode ?? "cross_sectional_fallback"] ?? paymentModel.model_mode}`
                            : "Modelo de riesgo en espera de calibración"}
                        </p>
                      </div>
                      <span
                        className={`inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                          paymentModel?.supervised_model_used
                            ? "bg-epm-tint border-[#CBE5D6] text-epm-deep"
                            : "bg-risk-medium-bg border-risk-medium-border text-risk-medium"
                        }`}
                      >
                        {paymentModel?.supervised_model_used
                          ? `Validación cruzada OOF (${paymentModel.cv_folds} folds)`
                          : "Fallback determinista"}
                      </span>
                    </div>

                    {paymentModel ? (
                      <>
                        <dl className="grid grid-cols-2 sm:grid-cols-4 gap-3 tabular-nums">
                          <div className="rounded-xl border border-border-epm bg-canvas p-3">
                            <dt className="text-[11px] font-medium text-ink-muted">ROC-AUC (OOF)</dt>
                            <dd className="mt-1 text-xl font-bold text-epm-primary">
                              {formatDec3(paymentModel.roc_auc)}
                            </dd>
                          </div>
                          <div className="rounded-xl border border-border-epm bg-canvas p-3">
                            <dt className="text-[11px] font-medium text-ink-muted">PR-AUC (OOF)</dt>
                            <dd className="mt-1 text-xl font-bold text-ink">
                              {formatDec3(paymentModel.pr_auc)}
                            </dd>
                          </div>
                          <div className="rounded-xl border border-border-epm bg-canvas p-3">
                            <dt className="text-[11px] font-medium text-ink-muted">Brier Score</dt>
                            <dd className="mt-1 text-xl font-bold text-ink">
                              {formatDec3(paymentModel.brier_score)}
                            </dd>
                          </div>
                          <div className="rounded-xl border border-border-epm bg-canvas p-3">
                            <dt className="text-[11px] font-medium text-ink-muted">
                              Tasa positiva mora
                            </dt>
                            <dd className="mt-1 text-xl font-bold text-ink">
                              {formatDec1((paymentModel.positive_rate ?? 0) * 100)}%
                            </dd>
                          </div>
                        </dl>

                        {paymentModel.model_benchmark && paymentModel.model_benchmark.length > 0 && (
                          <div className="space-y-2 pt-2 border-t border-border-epm">
                            <p className="text-xs font-semibold text-ink">
                              Benchmark comparativo de modelos (OOF):
                            </p>
                            <div className="overflow-x-auto">
                              <table className="epm-table-clean w-full border-collapse text-xs tabular-nums">
                                <thead>
                                  <tr className="border-b border-border-epm text-ink-muted">
                                    <th scope="col" className="py-1.5 pe-3 text-start font-semibold">
                                      Modelo
                                    </th>
                                    <th scope="col" className="py-1.5 px-2 text-end font-semibold">
                                      ROC-AUC
                                    </th>
                                    <th scope="col" className="py-1.5 px-2 text-end font-semibold">
                                      PR-AUC
                                    </th>
                                    <th scope="col" className="py-1.5 ps-2 text-end font-semibold">
                                      Brier
                                    </th>
                                  </tr>
                                </thead>
                                <tbody className="divide-y divide-border-epm/70">
                                  {paymentModel.model_benchmark.map((row) => (
                                    <tr key={row.model_name}>
                                      <td className="py-1.5 pe-3 font-medium text-ink">
                                        {row.model_name}{" "}
                                        {row.selected && (
                                          <span className="ms-1 inline-flex items-center rounded-full bg-epm-tint px-1.5 py-0.5 text-[10px] font-semibold text-epm-deep">
                                            activo
                                          </span>
                                        )}
                                      </td>
                                      <td className="py-1.5 px-2 text-end">
                                        {formatDec3(row.roc_auc)}
                                      </td>
                                      <td className="py-1.5 px-2 text-end">
                                        {formatDec3(row.pr_auc)}
                                      </td>
                                      <td className="py-1.5 ps-2 text-end">
                                        {formatDec3(row.brier_score)}
                                      </td>
                                    </tr>
                                  ))}
                                </tbody>
                              </table>
                            </div>
                          </div>
                        )}

                        {paymentModel.top_features && paymentModel.top_features.length > 0 && (
                          <div className="space-y-2.5 pt-2 border-t border-border-epm">
                            <p className="text-xs font-semibold text-ink">
                              Principales predictores estandarizados (|coef|):
                            </p>
                            <ul className="space-y-2">
                              {paymentModel.top_features.map((feat) => {
                                const pct = Math.min(
                                  100,
                                  Math.max(
                                    8,
                                    (Math.abs(feat.importance) / maxFeatureImportance) * 100,
                                  ),
                                );
                                return (
                                  <li key={feat.feature} className="space-y-1 text-xs">
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="text-ink font-medium">{feat.label}</span>
                                      <span className="font-bold text-epm-deep tabular-nums">
                                        {formatDec3(feat.importance)}
                                      </span>
                                    </div>
                                    <div className="h-2 w-full rounded-full bg-subtle overflow-hidden">
                                      <div
                                        className="h-full rounded-full bg-epm-primary"
                                        style={{ width: `${pct}%` }}
                                      />
                                    </div>
                                  </li>
                                );
                              })}
                            </ul>
                          </div>
                        )}
                      </>
                    ) : (
                      <p className="text-xs text-ink-muted">
                        Ejecuta el pipeline actualizado para auditar las métricas de calibración
                        OOF.
                      </p>
                    )}
                  </section>

                  <section className="lg:col-span-5 rounded-2xl border border-border-epm bg-surface p-5 flex flex-col justify-between gap-4 shadow-[var(--shadow-card)]">
                    <div className="space-y-2">
                      <div className="flex items-center gap-2">
                        <Activity className="size-4 text-epm-deep" aria-hidden="true" />
                        <h2 className="text-base font-bold text-ink">Coherencia NILM promedio</h2>
                      </div>
                      <p className="text-xs text-ink-muted leading-relaxed">
                        Ajuste L1 entre la reconstrucción de bloques AMI de 24 horas (5 señales) y
                        la curva real medida por hogar suficiente.
                      </p>
                    </div>

                    <div className="rounded-xl border border-border-epm bg-canvas p-4 space-y-2">
                      <p className="text-3xl font-extrabold text-epm-primary tabular-nums">
                        {status.avg_nilm_coherence !== null &&
                        status.avg_nilm_coherence !== undefined
                          ? `${formatDec1(status.avg_nilm_coherence * 100)}%`
                          : "N/D"}
                      </p>
                      <div className="h-2.5 w-full rounded-full bg-border-epm overflow-hidden">
                        <div
                          className="h-full rounded-full bg-epm-primary"
                          style={{
                            width: `${Math.min(100, Math.max(0, (status.avg_nilm_coherence ?? 0) * 100))}%`,
                          }}
                        />
                      </div>
                      <p className="text-[11px] text-ink-muted">
                        Escala 0–100%: mide fidelidad estructural de la descomposición horaria sin
                        submedición.
                      </p>
                    </div>

                    <ul className="space-y-2 text-xs text-ink-muted border-t border-border-epm pt-3">
                      <li className="flex items-center justify-between gap-2">
                        <span>Separación estricta de ejes</span>
                        <strong className="text-epm-deep">ICE ≠ Riesgo Tarifario</strong>
                      </li>
                      <li className="flex items-center justify-between gap-2">
                        <span>Capa 1 medida AMI</span>
                        <strong className="text-ink tabular-nums">100,0% exacta</strong>
                      </li>
                      <li className="flex items-center justify-between gap-2">
                        <span>Capa 2 sin submedición</span>
                        <strong className="text-ink">Rangos orientativos</strong>
                      </li>
                    </ul>
                  </section>
                </div>
              ),
            },
            {
              id: "correlaciones",
              label: "Correlaciones y Hallazgos",
              badge: String(correlations.length),
              content: (
                <div className="space-y-5">
                  {keyFindings.length > 0 && (
                    <section
                      aria-label="Hallazgos clave de auditoría"
                      className="grid md:grid-cols-3 gap-4"
                    >
                      {keyFindings.map((finding) => (
                        <article
                          key={finding.key}
                          className="rounded-2xl border border-border-epm bg-surface p-4 sm:p-5 space-y-2 shadow-[var(--shadow-card)]"
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="inline-flex items-center gap-1 rounded-full bg-epm-tint border border-[#CBE5D6] px-2.5 py-0.5 text-[11px] font-semibold text-epm-deep">
                              <Sparkles className="size-3" aria-hidden="true" />
                              {DIMENSION_LABELS[finding.dimension] ?? finding.dimension}
                            </span>
                            <span className="text-sm font-bold text-epm-primary tabular-nums">
                              {finding.metric_value}
                            </span>
                          </div>
                          <h3 className="text-sm font-bold text-ink leading-snug">
                            {finding.headline}
                          </h3>
                          <p className="text-xs text-ink-muted leading-relaxed">{finding.detail}</p>
                        </article>
                      ))}
                    </section>
                  )}

                  <section className="rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)]">
                    <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border-epm pb-4">
                      <div>
                        <div className="flex items-center gap-2">
                          <GitCompareArrows className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base font-bold text-ink">
                            Correlaciones estadísticas y lectura ejecutiva (Spearman &rho;)
                          </h2>
                        </div>
                        <p className="text-xs text-ink-muted mt-1">
                          Evaluación no paramétrica sobre hogares suficientes para validar invarianza
                          de tamaño, señales NILM, notificaciones y riesgo de pago.
                        </p>
                      </div>

                      <div
                        role="group"
                        aria-label="Filtrar correlaciones por eje"
                        className="flex flex-wrap gap-1.5"
                      >
                        {CORRELATION_CATEGORIES.map((cat) => {
                          const pressed = selectedCategory === cat.id;
                          return (
                            <button
                              key={cat.id}
                              type="button"
                              aria-pressed={pressed}
                              onClick={() => setSelectedCategory(cat.id)}
                              className={`relative rounded-full px-3 py-1 text-xs font-semibold border transition-colors ${
                                pressed
                                  ? "text-white border-transparent"
                                  : "bg-canvas text-ink-muted border-border-epm hover:text-ink hover:bg-subtle"
                              }`}
                            >
                              {pressed && (
                                <m.span
                                  layoutId="epm-audit-filter-pill"
                                  transition={SPRING_SNAPPY}
                                  aria-hidden="true"
                                  className="absolute inset-0 rounded-full bg-epm-deep"
                                />
                              )}
                              <span className="relative z-10">{cat.label}</span>
                            </button>
                          );
                        })}
                      </div>
                    </div>

                    {filteredCorrelations.length === 0 ? (
                      <div className="rounded-xl border border-border-epm bg-canvas p-5 text-center space-y-1">
                        <p className="text-sm font-semibold text-ink">
                          Sin correlaciones disponibles en esta vista
                        </p>
                        <p className="text-xs text-ink-muted">
                          Ejecuta el pipeline para calcular las correlaciones de Spearman sobre la
                          cohorte suficiente.
                        </p>
                      </div>
                    ) : (
                      <div className="grid md:grid-cols-2 gap-4">
                        {filteredCorrelations.map((item) => {
                          const badge = STRENGTH_BADGES[item.strength] ?? STRENGTH_BADGES.nula;
                          const magnitudePct = Math.min(50, Math.abs(item.coefficient) * 50);
                          const isPositive = item.coefficient >= 0;
                          const pLabel =
                            item.p_value === null || item.p_value === undefined
                              ? "p: N/D"
                              : item.p_value < 0.001
                                ? "p < 0,001"
                                : `p = ${formatDec3(item.p_value)}`;
                          const qLabel =
                            item.q_value === null || item.q_value === undefined
                              ? null
                              : item.q_value < 0.001
                                ? "q < 0,001"
                                : `q = ${formatDec3(item.q_value)}`;

                          return (
                            <article
                              key={item.key}
                              className="rounded-xl border border-border-epm bg-canvas/60 p-4 space-y-3"
                            >
                              <div className="flex items-start justify-between gap-2">
                                <h3 className="text-sm font-bold text-ink leading-snug">
                                  {item.headline}
                                </h3>
                                <span
                                  className={`shrink-0 inline-flex items-center rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${badge.className}`}
                                >
                                  {badge.label}
                                </span>
                              </div>

                              <p className="text-xs text-ink-muted leading-relaxed">
                                {item.interpretation}
                              </p>

                              <div className="space-y-1.5 pt-1">
                                <div className="flex items-center justify-between text-[11px] text-ink-muted">
                                  <span>
                                    {item.var_x_label} vs. {item.var_y_label}
                                  </span>
                                  <span className="font-bold text-ink tabular-nums">
                                    &rho; = {formatDec3(item.coefficient)}
                                  </span>
                                </div>

                                <div
                                  className="relative h-2 w-full rounded-full bg-subtle overflow-hidden"
                                  aria-hidden="true"
                                >
                                  <div className="absolute left-1/2 top-0 bottom-0 w-px bg-border-epm" />
                                  <div
                                    className={`absolute top-0 bottom-0 rounded-full ${
                                      isPositive ? "bg-epm-primary" : "bg-risk-medium"
                                    }`}
                                    style={{
                                      left: isPositive ? "50%" : `${50 - magnitudePct}%`,
                                      width: `${Math.max(2, magnitudePct)}%`,
                                    }}
                                  />
                                </div>

                                <div className="flex items-center justify-between text-[11px] text-ink-muted tabular-nums">
                                  <span>
                                    {pLabel}
                                    {qLabel ? ` · ${qLabel} (BH-FDR)` : ""}
                                  </span>
                                  <span>n = {formatInt(item.sample_size)} hogares</span>
                                </div>
                              </div>
                            </article>
                          );
                        })}
                      </div>
                    )}
                  </section>
                </div>
              ),
            },
            {
              id: "sensibilidad",
              label: "Sensibilidad y Silhouette",
              content: (
                <div className="grid lg:grid-cols-12 gap-5 items-stretch">
                  <section className="lg:col-span-7 rounded-2xl border border-border-epm bg-surface shadow-[var(--shadow-card)] overflow-hidden flex flex-col justify-between">
                    <div className="p-5 border-b border-border-epm flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <Scale className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base font-bold text-ink">
                            Sensibilidad de pesos del ICE (Spearman &rho;)
                          </h2>
                        </div>
                        <p className="text-xs text-ink-muted mt-1">
                          Estabilidad del ranking ICE frente a pesos iguales y entropía/varianza.
                        </p>
                      </div>
                      <span
                        className={`inline-flex items-center gap-1.5 rounded-full border px-3 py-1 text-xs font-semibold tabular-nums ${
                          stabilityBadge.tone === "stable"
                            ? "bg-epm-tint border-[#CBE5D6] text-epm-deep"
                            : stabilityBadge.tone === "moderate"
                              ? "bg-risk-medium-bg border-risk-medium-border text-risk-medium"
                              : "bg-risk-high-bg border-risk-high-border text-risk-high"
                        }`}
                      >
                        {stabilityBadge.tone === "stable" ? (
                          <CheckCircle2 className="size-3.5" aria-hidden="true" />
                        ) : (
                          <AlertTriangle className="size-3.5" aria-hidden="true" />
                        )}
                        <span>{stabilityBadge.label}</span>
                      </span>
                    </div>

                    <div className="overflow-x-auto flex-1">
                      <table className="w-full text-start border-collapse">
                        <caption className="visually-hidden">
                          Resultados de sensibilidad Spearman entre esquemas de ponderación del ICE
                        </caption>
                        <thead>
                          <tr className="bg-subtle/80 border-b border-border-epm text-xs font-semibold text-ink-muted">
                            <th scope="col" className="py-3 ps-5 pe-3 text-start">
                              Esquema
                            </th>
                            <th scope="col" className="py-3 px-3 text-end">
                              Spearman (&rho;)
                            </th>
                            <th scope="col" className="py-3 px-3 text-end">
                              Cambio rango
                            </th>
                            <th scope="col" className="py-3 ps-3 pe-5 text-end">
                              Top 20
                            </th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-epm text-sm tabular-nums">
                          {status.sensitivity.map((row, idx) => (
                            <tr key={row.scheme} className={idx === 0 ? "bg-epm-tint/35" : ""}>
                              <td className="py-3.5 ps-5 pe-3 font-semibold text-ink">
                                {row.scheme}
                                {idx === 0 && (
                                  <span className="ms-2 inline-block text-[11px] font-semibold px-2 py-0.5 rounded-full bg-epm-deep text-white">
                                    Referencia
                                  </span>
                                )}
                              </td>
                              <td className="py-3.5 px-3 text-end font-bold text-epm-primary">
                                {formatDec3(row.spearman_rho)}
                              </td>
                              <td className="py-3.5 px-3 text-end text-ink-muted">
                                {row.mean_rank_shift === 0
                                  ? "Referencia"
                                  : `± ${formatDec1(row.mean_rank_shift)} pos.`}
                              </td>
                              <td className="py-3.5 ps-3 pe-5 text-end font-semibold text-ink">
                                {formatDec1(row.top_20_agreement * 100)}%
                              </td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  </section>

                  <section className="lg:col-span-5 rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)] flex flex-col justify-between">
                    <div className="flex items-start justify-between gap-3">
                      <div>
                        <h2 className="text-base font-bold text-ink">
                          Cohesión de segmentación (Silhouette)
                        </h2>
                        <p className="text-xs text-ink-muted mt-0.5">
                          Clústeres K-Means balanceado 50/50 sobre bloques e indicadores.
                        </p>
                      </div>
                      <div className="text-end shrink-0">
                        <span className="text-2xl font-bold text-epm-primary tabular-nums">
                          {formatDec3(weightedGlobalSilhouette)}
                        </span>
                        <p className="text-[11px] font-medium text-ink-muted">Global (k=4)</p>
                      </div>
                    </div>

                    {sweepEntries.length > 0 && (
                      <div className="flex flex-wrap items-center gap-2 text-[11px] tabular-nums">
                        <span className="font-semibold text-ink-muted">Barrido k:</span>
                        {sweepEntries.map(([kLabel, silVal]) => (
                          <span
                            key={kLabel}
                            className={`rounded-full px-2.5 py-0.5 border font-semibold ${
                              kLabel === "k=4"
                                ? "bg-epm-tint border-[#CBE5D6] text-epm-deep"
                                : "bg-canvas border-border-epm text-ink-muted"
                            }`}
                          >
                            {kLabel}: {formatDec3(silVal)}
                          </span>
                        ))}
                      </div>
                    )}

                    {status.silhouette_rows.length > 0 && (
                      <div className="h-[220px] w-full">
                        <ResponsiveContainer width="100%" height="100%">
                          <BarChart
                            data={status.silhouette_rows.map((r) => ({
                              ...r,
                              axisLabel: `${r.label} (${formatInt(r.count)})`,
                            }))}
                            layout="vertical"
                            margin={{ top: 4, right: 16, left: 6, bottom: 4 }}
                          >
                            <CartesianGrid
                              strokeDasharray="3 3"
                              stroke="#E5ECE8"
                              horizontal={false}
                            />
                            <XAxis
                              type="number"
                              domain={[0, 1]}
                              tick={{ fontSize: 11, fill: "#52635B" }}
                              axisLine={{ stroke: "#DCE4E0" }}
                              tickLine={false}
                            />
                            <YAxis
                              type="category"
                              dataKey="axisLabel"
                              width={155}
                              tick={{ fontSize: 11, fill: "#14201A" }}
                              axisLine={false}
                              tickLine={false}
                            />
                            <Tooltip
                              contentStyle={CHART_TOOLTIP_STYLE}
                              formatter={(value) => [formatDec3(Number(value)), "Silhouette"]}
                            />
                            <Bar
                              dataKey="silhouette"
                              radius={[0, 6, 6, 0]}
                              isAnimationActive={false}
                            >
                              {status.silhouette_rows.map((entry) => (
                                <Cell
                                  key={entry.segment}
                                  fill={getSegmentVisual(entry.segment, entry.label).color}
                                />
                              ))}
                            </Bar>
                          </BarChart>
                        </ResponsiveContainer>
                      </div>
                    )}
                  </section>
                </div>
              ),
            },
            {
              id: "supuestos",
              label: "Supuestos",
              badge: String(status.assumptions.length),
              content: (
                <section className="rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)]">
                  <div className="flex items-center gap-2">
                    <Layers className="size-4 text-epm-deep" aria-hidden="true" />
                    <h2 className="text-base font-bold text-ink">Panel de supuestos activos</h2>
                  </div>

                  <ul className="grid sm:grid-cols-2 lg:grid-cols-3 gap-3.5">
                    {status.assumptions.map((assumption, idx) => (
                      <li
                        key={assumption}
                        className="rounded-xl border border-border-epm bg-canvas/70 p-3.5 space-y-1"
                      >
                        <p className="text-[11px] font-semibold text-epm-mid tabular-nums">
                          Supuesto #{idx + 1}
                        </p>
                        <p className="text-xs font-medium text-ink leading-relaxed">{assumption}</p>
                      </li>
                    ))}
                  </ul>
                </section>
              ),
            },
          ] satisfies SectionTabItem[]
        }
      />
    </AppShell>
  );
}
