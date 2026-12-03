import { useMemo, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  Cpu,
  Database,
  FlaskConical,
  GitCompareArrows,
  Layers,
  Scale,
  ShieldCheck,
  Sparkles,
} from "lucide-react";
import { m } from "motion/react";
import { SPRING_SNAPPY, shouldAnimateCharts } from "~/lib/motion";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { AppShell } from "~/components/AppShell";
import { ConceptHintButton, SectionGlossaryTrigger } from "~/components/ConceptGlossary";
import { SectionTabs, type SectionTabItem } from "~/components/SectionTabs";
import type { GlossarySectionId } from "~/lib/glossary";
import { getSegmentVisual } from "~/config/segments";
import { apiClient, type DataStatusResponse } from "~/lib/api/client";
import { CHART_TOOLTIP_STYLE } from "~/lib/chart-helpers";
import { formatCop, formatDec1, formatDec2, formatDec3, formatInt } from "~/lib/format";
import type { Route } from "./+types/epm.auditoria";

const SUBINDEX_LABELS: Record<string, string> = {
  curva_punta: "Curva y Punta",
  estabilidad: "Estabilidad (MAD)",
  carga_base: "Carga Base Nocturna",
  calidad_electrica: "Calidad Eléctrica",
};

const MODEL_MODE_LABELS: Record<string, string> = {
  prospective_lag: "Validación temporal prospectiva (t-1 → t)",
  panel_oof_groupkfold: "Panel OOF GroupKFold (sin fuga)",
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
  const activeK = status.active_k || status.silhouette_rows.length || 4;
  const hasNotifications = Boolean(status.has_notifications);
  const visibleCorrelationCategories = useMemo(
    () =>
      CORRELATION_CATEGORIES.filter((cat) => hasNotifications || cat.id !== "notificaciones"),
    [hasNotifications],
  );
  const billingAudit = status.billing_status_audit ?? {};
  const billingReconciliation = status.billing_ami_reconciliation ?? null;
  const externalReferences = status.external_references ?? [];
  const correlations = useMemo(() => status.correlations ?? [], [status.correlations]);
  const keyFindings = status.key_findings ?? [];
  const coherencePct =
    status.avg_nilm_coherence !== null && status.avg_nilm_coherence !== undefined
      ? Math.min(100, Math.max(0, status.avg_nilm_coherence * 100))
      : null;
  const coherenceRingData = useMemo(
    () => [
      { name: "Coherencia", value: coherencePct ?? 0 },
      { name: "Restante", value: 100 - (coherencePct ?? 0) },
    ],
    [coherencePct],
  );
  const filteredCorrelations = useMemo(() => {
    const activeCat =
      !hasNotifications && selectedCategory === "notificaciones" ? "all" : selectedCategory;
    if (activeCat === "all") return correlations;
    return correlations.filter((item) => item.category === activeCat);
  }, [correlations, hasNotifications, selectedCategory]);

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
        headerRight={
          <SectionGlossaryTrigger
            sectionId={
              (activeTab === "correlaciones"
                ? "auditoria_correlaciones"
                : activeTab === "supuestos"
                  ? "auditoria_supuestos"
                  : activeTab === "escalabilidad"
                    ? "auditoria_escalabilidad"
                    : "auditoria_modelos") satisfies GlossarySectionId
            }
          />
        }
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
                          <ConceptHintButton conceptId="roc_pr_brier" sectionId="auditoria_modelos" />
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
                              <table className="w-full border-collapse text-xs tabular-nums">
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

                    <div className="rounded-xl border border-border-epm bg-canvas p-4 flex flex-col items-center text-center gap-2">
                      <div
                        className="h-[176px] w-[176px] mx-auto relative"
                        role="img"
                        aria-label={
                          coherencePct !== null
                            ? `Coherencia NILM promedio: ${formatDec1(coherencePct)}%`
                            : "Coherencia NILM promedio no disponible"
                        }
                      >
                        <ResponsiveContainer width="100%" height="100%">
                          <PieChart>
                            <Pie
                              data={coherenceRingData}
                              dataKey="value"
                              cx="50%"
                              cy="50%"
                              startAngle={90}
                              endAngle={-270}
                              innerRadius={56}
                              outerRadius={74}
                              stroke="none"
                              cornerRadius={8}
                              isAnimationActive={shouldAnimateCharts()}
                            >
                              <Cell fill="#007934" />
                              <Cell fill="#DCE4E0" />
                            </Pie>
                          </PieChart>
                        </ResponsiveContainer>
                        <div className="pointer-events-none absolute inset-0 flex flex-col items-center justify-center text-center">
                          <span className="text-3xl font-extrabold text-epm-primary tabular-nums leading-none">
                            {coherencePct !== null ? `${formatDec1(coherencePct)}%` : "N/D"}
                          </span>
                          <span className="text-[11px] font-medium text-ink-muted mt-1">
                            Coherencia L1
                          </span>
                        </div>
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

                  <section className="lg:col-span-7 rounded-2xl border border-border-epm bg-surface shadow-[var(--shadow-card)] overflow-hidden flex flex-col justify-between">
                    <div className="p-5 border-b border-border-epm flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <div className="flex items-center gap-2">
                          <Scale className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base font-bold text-ink">
                            Sensibilidad de pesos del ICE (Spearman &rho;)
                          </h2>
                          <ConceptHintButton conceptId="spearman_rho" sectionId="auditoria_modelos" />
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
                        <div className="flex items-center gap-2">
                          <h2 className="text-base font-bold text-ink">
                            Cohesión de segmentación (Silhouette)
                          </h2>
                          <ConceptHintButton
                            conceptId="silhouette_k"
                            sectionId="auditoria_modelos"
                            align="end"
                          />
                        </div>
                        <p className="text-xs text-ink-muted mt-0.5">
                          Clústeres K-Means balanceado 50/50 sobre bloques e indicadores.
                        </p>
                      </div>
                      <div className="text-end shrink-0">
                        <span className="text-2xl font-bold text-epm-primary tabular-nums">
                          {formatDec3(weightedGlobalSilhouette)}
                        </span>
                        <p className="text-[11px] font-medium text-ink-muted">
                          Global (k={activeK})
                        </p>
                      </div>
                    </div>

                    {sweepEntries.length > 0 && (
                      <div className="flex flex-wrap items-center gap-2 text-[11px] tabular-nums">
                        <span className="font-semibold text-ink-muted">Barrido k:</span>
                        {sweepEntries.map(([kLabel, silVal]) => (
                          <span
                            key={kLabel}
                            className={`rounded-full px-2.5 py-0.5 border font-semibold ${
                              kLabel === `k=${activeK}`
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

                  <section className="lg:col-span-12 rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)]">
                    <div className="flex flex-wrap items-start justify-between gap-3 border-b border-border-epm pb-3">
                      <div>
                        <h2 className="text-base font-bold text-ink">
                          Auditoría de Facturación y Homologación (Facturas ↔ AMI)
                        </h2>
                        <p className="text-xs text-ink-muted mt-0.5">
                          Política híbrida de estados &laquo;Cancelada&raquo;, definición de mora
                          (&gt; 5 días) y conciliación energética contra lecturas horarias AMI.
                        </p>
                      </div>
                      {typeof billingAudit.policy === "string" && billingAudit.policy.length > 0 && (
                        <span className="inline-flex items-center rounded-full border border-border-epm bg-canvas px-2.5 py-1 text-[11px] font-semibold text-epm-deep">
                          {billingAudit.policy}
                        </span>
                      )}
                    </div>

                    <div className="grid md:grid-cols-2 gap-4 text-xs">
                      <div className="rounded-xl border border-border-epm bg-canvas/70 p-4 space-y-2 tabular-nums">
                        <p className="font-bold text-ink">Regla híbrida «Cancelada» y mora</p>
                        {Object.keys(billingAudit).length > 0 ? (
                          <ul className="space-y-1.5 text-ink-muted">
                            <li className="flex justify-between gap-2">
                              <span>Facturas retenidas / crudas</span>
                              <strong className="text-ink">
                                {formatInt(Number(billingAudit.retained_rows ?? 0))} /{" "}
                                {formatInt(Number(billingAudit.raw_rows ?? 0))}
                              </strong>
                            </li>
                            <li className="flex justify-between gap-2">
                              <span>Cancelada sin pago (hermanas)</span>
                              <strong className="text-ink">
                                {formatInt(Number(billingAudit.cancelada_unpaid_excluded ?? 0))}{" "}
                                excluidas sin pago
                              </strong>
                            </li>
                            <li className="flex justify-between gap-2">
                              <span>Cancelada pagadas con hermana / retenidas</span>
                              <strong className="text-ink">
                                {formatInt(
                                  Number(billingAudit.cancelada_paid_with_sibling_excluded ?? 0),
                                )}{" "}
                                excluidas ·{" "}
                                {formatInt(Number(billingAudit.cancelada_paid_retained ?? 0))}{" "}
                                retenidas
                              </strong>
                            </li>
                          </ul>
                        ) : (
                          <p className="text-ink-muted">
                            Sin desglose crudo de facturas disponible en esta corrida.
                          </p>
                        )}
                        {paymentModel?.target_definition && (
                          <p className="pt-2 border-t border-border-epm/70 text-[11px] text-ink-muted">
                            <strong>Definición mora:</strong> {paymentModel.target_definition}
                          </p>
                        )}
                        {paymentModel?.mora_cop_at_risk != null &&
                          paymentModel.mora_cop_at_risk > 0 && (
                            <p className="text-[11px] text-risk-high font-semibold">
                              Cartera en riesgo estimada:{" "}
                              {formatCop(paymentModel.mora_cop_at_risk)}
                            </p>
                          )}
                      </div>

                      <div className="rounded-xl border border-border-epm bg-canvas/70 p-4 space-y-2 tabular-nums">
                        <p className="font-bold text-ink">
                          Conciliación kWh facturados vs. medidor AMI
                        </p>
                        {billingReconciliation ? (
                          <>
                            <ul className="space-y-1.5 text-ink-muted">
                              <li className="flex justify-between gap-2">
                                <span>Ciclos comparados</span>
                                <strong className="text-ink">
                                  {formatInt(billingReconciliation.cycles_compared)}
                                </strong>
                              </li>
                              <li className="flex justify-between gap-2">
                                <span>Razón mediana (P25–P75)</span>
                                <strong className="text-epm-primary">
                                  {billingReconciliation.median_ratio != null
                                    ? formatDec2(billingReconciliation.median_ratio)
                                    : "N/D"}{" "}
                                  (
                                  {billingReconciliation.p25_ratio != null
                                    ? formatDec2(billingReconciliation.p25_ratio)
                                    : "—"}
                                  –
                                  {billingReconciliation.p75_ratio != null
                                    ? formatDec2(billingReconciliation.p75_ratio)
                                    : "—"}
                                  )
                                </strong>
                              </li>
                              <li className="flex justify-between gap-2">
                                <span>Diferencia absoluta media</span>
                                <strong className="text-ink">
                                  {billingReconciliation.mean_abs_diff_pct != null
                                    ? `${formatDec1(billingReconciliation.mean_abs_diff_pct)}%`
                                    : "N/D"}
                                </strong>
                              </li>
                            </ul>
                            {billingReconciliation.note && (
                              <p className="pt-2 border-t border-border-epm/70 text-[11px] text-ink-muted">
                                {billingReconciliation.note}
                              </p>
                            )}
                          </>
                        ) : (
                          <p className="text-ink-muted">
                            Sin ciclos conciliados disponibles en esta corrida.
                          </p>
                        )}
                      </div>
                    </div>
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
                          <p className="text-xs text-ink-muted leading-relaxed">
                            {finding.detail.replace(
                              /comportamiento eléctrico \(ICE\)/gi,
                              "comportamiento energético (ICE)",
                            )}
                          </p>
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
                          <ConceptHintButton
                            conceptId="spearman_rho"
                            sectionId="auditoria_correlaciones"
                          />
                          <ConceptHintButton
                            conceptId="q_value_bh_fdr"
                            sectionId="auditoria_correlaciones"
                          />
                        </div>
                        <p className="text-xs text-ink-muted mt-1">
                          Evaluación no paramétrica sobre hogares suficientes para validar invarianza
                          de tamaño, señales NILM
                          {hasNotifications ? ", notificaciones" : ""} y riesgo de pago.
                        </p>
                      </div>

                      <div
                        role="group"
                        aria-label="Filtrar correlaciones por eje"
                        className="flex flex-wrap gap-1.5"
                      >
                        {visibleCorrelationCategories.map((cat) => {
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

                  {externalReferences.length > 0 && (
                    <details className="rounded-xl border border-border-epm bg-canvas/60 p-4 space-y-3">
                      <summary className="cursor-pointer select-none text-sm font-bold text-ink flex items-center justify-between gap-2">
                        <span>Fuentes Regulatorias y Sectoriales (2022–2026)</span>
                        <span className="text-xs font-semibold text-epm-primary tabular-nums">
                          {formatInt(externalReferences.length)} fuentes
                        </span>
                      </summary>
                      <div className="overflow-x-auto pt-2">
                        <table className="w-full text-left border-collapse text-xs">
                          <thead>
                            <tr className="border-b border-border-epm text-ink-muted">
                              <th className="py-2 pe-3 font-semibold">Área</th>
                              <th className="py-2 pe-3 font-semibold">Entidad</th>
                              <th className="py-2 pe-3 font-semibold">Documento</th>
                              <th className="py-2 pe-3 font-semibold">Año</th>
                              <th className="py-2 pe-3 font-semibold">Consulta</th>
                              <th className="py-2 font-semibold">Justificación</th>
                            </tr>
                          </thead>
                          <tbody className="divide-y divide-border-epm/70">
                            {externalReferences.map((ref) => (
                              <tr key={`${ref.entity}-${ref.document}`} className="align-top">
                                <td className="py-2 pe-3 font-semibold text-ink">
                                  {ref.decision_area}
                                </td>
                                <td className="py-2 pe-3 text-ink-muted">{ref.entity}</td>
                                <td className="py-2 pe-3 font-medium text-epm-deep">
                                  {ref.document}{" "}
                                  <span className="text-[11px] text-ink-muted">
                                    ({ref.source_domain})
                                  </span>
                                </td>
                                <td className="py-2 pe-3 tabular-nums text-ink-muted">
                                  {ref.year}
                                </td>
                                <td className="py-2 pe-3 tabular-nums text-ink-muted whitespace-nowrap">
                                  {ref.consulted_at}
                                </td>
                                <td className="py-2 text-ink-muted">{ref.justification}</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    </details>
                  )}
                </section>
              ),
            },
            {
              id: "escalabilidad",
              label: "Escalabilidad y Fase 2",
              badge: "M&V + IA",
              content: (
                <div className="grid lg:grid-cols-12 gap-5 items-stretch">
                  <section className="lg:col-span-6 rounded-2xl border border-border-epm bg-surface p-5 space-y-4 shadow-[var(--shadow-card)]">
                    <div className="flex flex-wrap items-start justify-between gap-2">
                      <div>
                        <div className="flex items-center gap-2">
                          <FlaskConical className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base font-bold text-ink">
                            Piloto Causal M&amp;V (IPMVP Opción C / RCT + DiD)
                          </h2>
                          <ConceptHintButton
                            conceptId="mv_pilot_ipmvp"
                            sectionId="auditoria_escalabilidad"
                          />
                        </div>
                        <p className="text-xs text-ink-muted mt-1">
                          Del potencial simulado al ahorro medido en medidor principal AMI durante
                          3–6 meses con ajuste climático CDD/HDD y estratificación 24h.
                        </p>
                      </div>
                    </div>

                    <div className="grid grid-cols-3 gap-2.5 text-xs tabular-nums">
                      <div className="rounded-xl border border-border-epm bg-canvas p-3">
                        <p className="text-[11px] text-ink-muted">CV pico real</p>
                        <p className="font-bold text-ink mt-0.5">0,17</p>
                      </div>
                      <div className="rounded-xl border border-border-epm bg-canvas p-3">
                        <p className="text-[11px] text-ink-muted">Potencia / α</p>
                        <p className="font-bold text-ink mt-0.5">80% · 0,05</p>
                      </div>
                      <div className="rounded-xl border border-border-epm bg-canvas p-3">
                        <p className="text-[11px] text-ink-muted">Atrición</p>
                        <p className="font-bold text-ink mt-0.5">+15%</p>
                      </div>
                    </div>

                    <div className="overflow-x-auto">
                      <table className="w-full text-left border-collapse text-xs tabular-nums">
                        <thead>
                          <tr className="border-b border-border-epm text-ink-muted">
                            <th className="py-2 pe-3 font-semibold">Protocolo</th>
                            <th className="py-2 pe-3 font-semibold">MDE</th>
                            <th className="py-2 pe-3 font-semibold">Por brazo</th>
                            <th className="py-2 font-semibold">Total muestra</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-border-epm/70">
                          <tr>
                            <td className="py-2.5 pe-3 font-medium text-ink">
                              IPMVP Opción C + DiD
                            </td>
                            <td className="py-2.5 pe-3 text-ink-muted">10%</td>
                            <td className="py-2.5 pe-3 text-ink-muted">55 hogares</td>
                            <td className="py-2.5 font-bold text-epm-primary">110 hogares</td>
                          </tr>
                          <tr>
                            <td className="py-2.5 pe-3 font-medium text-ink">
                              IPMVP Opción C + DiD
                            </td>
                            <td className="py-2.5 pe-3 text-ink-muted">8%</td>
                            <td className="py-2.5 pe-3 text-ink-muted">85 hogares</td>
                            <td className="py-2.5 font-bold text-epm-primary">170 hogares</td>
                          </tr>
                          <tr>
                            <td className="py-2.5 pe-3 font-medium text-ink">
                              IPMVP Opción C + DiD
                            </td>
                            <td className="py-2.5 pe-3 text-ink-muted">5%</td>
                            <td className="py-2.5 pe-3 text-ink-muted">216 hogares</td>
                            <td className="py-2.5 font-bold text-epm-deep">432 hogares</td>
                          </tr>
                        </tbody>
                      </table>
                    </div>
                  </section>

                  <section className="lg:col-span-6 rounded-2xl border border-[#CBE5D6] bg-epm-tint/30 p-5 space-y-4 shadow-[var(--shadow-card)] flex flex-col justify-between">
                    <div className="space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Cpu className="size-4 text-epm-deep" aria-hidden="true" />
                          <h2 className="text-base font-bold text-ink">
                            Fase 2: Copiloto IA On-Premise sobre OpenAPI (Sec. 13)
                          </h2>
                          <ConceptHintButton
                            conceptId="phase2_local_agent"
                            sectionId="auditoria_escalabilidad"
                            align="end"
                          />
                        </div>
                      </div>
                      <p className="text-xs text-ink-muted leading-relaxed">
                        Hoy EnergiQ garantiza cero alucinaciones con motor determinista local; la
                        capa FastAPI OpenAPI ya habilita conectar un modelo SLM corporativo dentro
                        de EPM sin enviar datos a la nube.
                      </p>
                    </div>

                    <div className="grid sm:grid-cols-3 gap-2.5 items-stretch text-xs">
                      <div className="rounded-xl border border-border-epm bg-surface p-3 space-y-1">
                        <p className="font-bold text-epm-deep">1. Core Local</p>
                        <p className="text-[11px] text-ink-muted leading-snug">
                          Artefactos Parquet/JSON auditados y reglas deterministas en{" "}
                          <code>src/energiq/</code>.
                        </p>
                      </div>
                      <div className="rounded-xl border border-border-epm bg-surface p-3 space-y-1">
                        <p className="font-bold text-epm-deep">2. FastAPI OpenAPI</p>
                        <p className="text-[11px] text-ink-muted leading-snug">
                          Herramientas tipadas (cartera, CREG, El Niño, simulador y campaña CSV).
                        </p>
                      </div>
                      <div className="rounded-xl border border-[#CBE5D6] bg-surface p-3 space-y-1">
                        <p className="font-bold text-epm-primary">3. SLM On-Premise</p>
                        <p className="text-[11px] text-ink-muted leading-snug">
                          Tool-calling para gestor EPM y asesor App EPM con cifras verificables.
                        </p>
                      </div>
                    </div>

                    <div className="rounded-xl border border-border-epm bg-surface px-3.5 py-2.5 flex flex-wrap items-center justify-between gap-2 text-[11px]">
                      <span className="font-semibold text-epm-deep inline-flex items-center gap-1.5">
                        <ArrowRight className="size-3.5" aria-hidden="true" />
                        <span>0 bytes a la nube · Cero alucinaciones numéricas (Sec. 13)</span>
                      </span>
                      <span className="text-ink-muted font-medium">
                        Especificación en docs/08
                      </span>
                    </div>
                  </section>
                </div>
              ),
            },
          ] satisfies SectionTabItem[]
        }
      />
    </AppShell>
  );
}
