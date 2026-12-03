"""Pydantic v2 API contracts for FastAPI OpenAPI and TypeScript schema.d.ts."""

from typing import Any, Literal

from pydantic import BaseModel, Field

DatasetMode = Literal["synthetic_demo", "epm_real"]
RiskLevel = Literal["bajo", "medio", "alto"]
QuestionKey = Literal["why_ice", "why_offers", "el_nino_impact", "tariff_shock"]


class HealthResponse(BaseModel):
    status: str = "ok"
    version: str
    artifacts_ready: bool = False


class WeightSensitivityRow(BaseModel):
    scheme: str
    spearman_rho: float
    mean_rank_shift: float
    top_20_agreement: float


class SegmentSilhouetteRow(BaseModel):
    segment: str
    label: str
    count: int
    silhouette: float


class PaymentModelFeature(BaseModel):
    feature: str
    label: str
    importance: float


class ModelBenchmarkEntry(BaseModel):
    model_name: str
    roc_auc: float | None = None
    pr_auc: float | None = None
    brier_score: float | None = None
    selected: bool = False


class PaymentModelSummary(BaseModel):
    supervised_model_used: bool = False
    model_name: str = "heuristic_fallback"
    model_mode: str = "cross_sectional_fallback"
    cv_folds: int = 0
    positive_rate: float = 0.0
    roc_auc: float | None = None
    pr_auc: float | None = None
    brier_score: float | None = None
    top_features: list[PaymentModelFeature] = Field(default_factory=list)
    model_benchmark: list[ModelBenchmarkEntry] | None = None
    target_definition: str | None = None
    cancelada_policy: str | None = None
    mora_cop_at_risk: float = 0.0


class BillingAmiReconciliation(BaseModel):
    cycles_compared: int = 0
    median_ratio: float | None = None
    p25_ratio: float | None = None
    p75_ratio: float | None = None
    mean_abs_diff_pct: float | None = None
    note: str = ""


class PillarImpactRow(BaseModel):
    pillar: str
    finding: str
    decision: str
    energy_impact: str
    money_impact_cop: str


class ExternalReferenceItem(BaseModel):
    decision_area: str
    entity: str
    document: str
    source_domain: str
    year: str
    consulted_at: str
    justification: str


class CorrelationFinding(BaseModel):
    key: str
    category: str
    var_x: str
    var_x_label: str
    var_y: str
    var_y_label: str
    method: str = "spearman"
    coefficient: float
    p_value: float | None = None
    q_value: float | None = None
    strength: str
    direction: str
    sample_size: int
    headline: str
    interpretation: str


class AuditKeyFinding(BaseModel):
    key: str
    dimension: str
    headline: str
    detail: str
    metric_label: str
    metric_value: str


class DataStatusResponse(BaseModel):
    dataset_mode: DatasetMode
    default_household_id: str | None = None
    total_households: int
    sufficient_households: int
    insufficient_households: int
    temporal_coverage_days: int
    active_subindices: list[str]
    has_power_quality: bool
    has_notifications: bool = False
    active_k: int = 0
    peer_stratification_used: bool = False
    sensitivity: list[WeightSensitivityRow]
    silhouette_rows: list[SegmentSilhouetteRow]
    silhouette_sweep: dict[str, float] = Field(default_factory=dict)
    payment_model: PaymentModelSummary | None = None
    avg_nilm_coherence: float | None = None
    correlations: list[CorrelationFinding] = Field(default_factory=list)
    key_findings: list[AuditKeyFinding] = Field(default_factory=list)
    billing_status_audit: dict[str, Any] = Field(default_factory=dict)
    billing_ami_reconciliation: BillingAmiReconciliation | None = None
    pillar_impact_matrix: list[PillarImpactRow] = Field(default_factory=list)
    external_references: list[ExternalReferenceItem] = Field(default_factory=list)
    assumptions: list[str]
    generated_at: str


class IceHistogramBin(BaseModel):
    bin_label: str
    min_ice: int
    max_ice: int
    count: int


class SegmentSummary(BaseModel):
    segment: str
    label: str
    households_count: int
    avg_ice: float
    avg_monthly_kwh: float
    share_pct: float
    potential_saving_kwh_month: float = 0.0
    potential_saving_cop_month: float = 0.0


class RiskDistributionItem(BaseModel):
    risk_level: RiskLevel
    count: int
    share_pct: float


class PortfolioSummaryResponse(BaseModel):
    dataset_mode: DatasetMode
    total_households: int
    avg_ice: float
    avg_monthly_kwh: float
    high_risk_households: int
    creg_surcharge_risk_households: int = 0
    total_potential_saving_cop_month: float
    ice_histogram: list[IceHistogramBin]
    tariff_risk_distribution: list[RiskDistributionItem]
    segments: list[SegmentSummary]
    pillar_impact_matrix: list[PillarImpactRow] = Field(default_factory=list)


class HouseholdSummaryItem(BaseModel):
    household_id: str
    segment: str
    segment_label: str
    ice_score: float | None = None
    tariff_risk_score: float
    tariff_risk_level: RiskLevel
    monthly_kwh: float
    potential_saving_kwh: float
    potential_saving_cop: float
    coverage_status: str
    personal_peak_hour: int | None = None
    creg_band: str | None = None
    top_offer_id: str | None = None
    top_offer_title: str | None = None
    top_offer_cost_cop: int | None = None
    top_offer_payback_months: int | None = None
    zero_cost_offers_count: int = 0
    zero_cost_saving_cop_month: float = 0.0


class HouseholdListResponse(BaseModel):
    dataset_mode: DatasetMode
    total: int
    page: int
    page_size: int
    items: list[HouseholdSummaryItem]


class CampaignSendHourBin(BaseModel):
    hour: int
    hour_label: str
    count: int


class CampaignNotificationItem(BaseModel):
    household_id: str
    segment_label: str
    priority_tier: str
    creg_band: str | None = None
    tariff_risk_level: RiskLevel
    personal_peak_hour: int | None = None
    optimal_send_hour: int
    send_window_label: str
    offer_id: str | None = None
    offer_title: str
    estimated_cost_cop: int = 0
    payback_months: int | None = None
    expected_saving_kwh_month: float = 0.0
    expected_saving_cop_month: float = 0.0
    push_title: str
    push_body: str


class CampaignStudioResponse(BaseModel):
    dataset_mode: DatasetMode
    total_households: int
    zero_cost_households: int
    creg_surcharge_households: int
    total_expected_saving_kwh_month: float
    total_expected_saving_cop_month: float
    send_hour_distribution: list[CampaignSendHourBin] = Field(default_factory=list)
    items: list[CampaignNotificationItem] = Field(default_factory=list)


class ElNinoSimulateRequest(BaseModel):
    preset: Literal["conservador", "base", "ambicioso", "personalizado"] = "base"
    adoption_rate: float = Field(default=0.30, ge=0.0, le=1.0)
    peak_shift_pct: float = Field(default=0.22, ge=0.0, le=1.0)
    tariff_increase_pct: float = Field(default=0.15, ge=0.0, le=1.0)
    horizon_months: int = Field(default=6, ge=1, le=24)


class HourlyElNinoPoint(BaseModel):
    hour: int
    hour_label: str
    baseline_kw: float
    flexible_kw: float


class ElNinoSegmentContribution(BaseModel):
    segment: str
    label: str
    households_count: int
    avg_peak_kw: float | None = None
    avoided_peak_mw: float
    share_pct: float


class ConfidenceInterval90(BaseModel):
    lower: float
    upper: float


class ElNinoSimulationResponse(BaseModel):
    dataset_mode: DatasetMode
    preset: str
    sample_households: int = 0
    sample_avoided_peak_mw: float
    sample_saved_gwh: float
    sample_saved_cop: float = 0.0
    cohort_scale_households: int
    cohort_avoided_peak_mw: float
    cohort_saved_gwh: float
    cohort_saved_cop: float = 0.0
    avoided_peak_mw_ci90: ConfidenceInterval90 | None = None
    saved_gwh_ci90: ConfidenceInterval90 | None = None
    sample_high_risk_households: int | None = None
    projected_high_risk_households: int
    protected_households_from_mora: int = 0
    sample_creg_surcharge_households: int = 0
    cohort_creg_surcharge_households: int = 0
    creg_surcharge_cop_avoided: float = 0.0
    equivalent_peak_homes: int = 0
    hydro_water_preserved_m3: float = 0.0
    hydro_olympic_pools_equiv: float = 0.0
    co2_avoided_tons_marginal: float = 0.0
    co2_avoided_tons_sin_avg: float = 0.0
    segment_contributions: list[ElNinoSegmentContribution] = Field(default_factory=list)
    peak_hours: list[int]
    hourly_curve: list[HourlyElNinoPoint]
    assumptions: list[str]


class IceSubIndices(BaseModel):
    curva_punta: float | None = None
    estabilidad: float | None = None
    carga_base: float | None = None
    calidad_electrica: float | None = None


class RiskDriverAttribution(BaseModel):
    feature: str
    label: str
    contribution: float
    direction: Literal["increases_risk", "reduces_risk"]


class TariffRiskSummary(BaseModel):
    score: float
    level: RiskLevel
    current_bill_cop: float
    projected_bill_increase_cop: float
    days_overdue: int
    delinquency_probability: float = 0.0
    risk_drivers: list[str] = Field(default_factory=list)
    risk_driver_attributions: list[RiskDriverAttribution] = Field(default_factory=list)


class HourlyCurvePoint(BaseModel):
    hour: int
    hour_label: str
    household_kwh: float
    segment_avg_kwh: float
    is_anomaly: bool = False


class AnomalyEvent(BaseModel):
    timestamp: str
    hour: int
    observed_kwh: float
    expected_kwh: float
    z_score: float
    reason: str


class EndUseLayer1(BaseModel):
    carga_base_pct: float
    bloque_diurno_pct: float
    pico_nocturno_pct: float
    componente_reactiva_o_picos_pct: float
    carga_base_kwh_month: float = 0.0
    bloque_diurno_kwh_month: float = 0.0
    pico_nocturno_kwh_month: float = 0.0
    componente_reactiva_o_picos_kwh_month: float = 0.0
    carga_base_cop_month: float = 0.0
    bloque_diurno_cop_month: float = 0.0
    pico_nocturno_cop_month: float = 0.0
    componente_reactiva_o_picos_cop_month: float = 0.0


class EndUseLayer2Range(BaseModel):
    key: str
    label: str
    min_pct: int
    max_pct: int
    estimated_kwh_min: float = 0.0
    estimated_kwh_max: float = 0.0
    estimated_cop_min: int = 0
    estimated_cop_max: int = 0
    signal_status: str = "moderada"
    is_orientative_proxy: bool = True


class EndUsesTwoLayers(BaseModel):
    layer_1_measured: EndUseLayer1
    layer_2_orientative: list[EndUseLayer2Range]
    coherence_score: float = 0.0
    methodology_note: str


class CregGoalSummary(BaseModel):
    meta_daily_kwh: float = 0.0
    recent_daily_kwh: float = 0.0
    ratio_pct: float = 0.0
    band: str = "neutral_90_110"
    excess_kwh_month: float = 0.0
    surcharge_factor: float = 1.30


class RecommendationItem(BaseModel):
    offer_id: str
    title: str
    category: str
    description: str
    saving_kwh_month: float
    saving_cop_month: float
    peak_reduction_kw: float
    estimated_cost_cop: int
    rule_reason: str
    trigger_signal: str = ""
    trigger_signal_label: str = ""
    linked_nilm_signal_key: str = ""
    projected_ice_delta: float = 0.0


class HouseholdDetailResponse(BaseModel):
    dataset_mode: DatasetMode
    household_id: str
    segment: str
    segment_label: str
    peer_group: str = "Portafolio global"
    coverage_status: str
    ice_score: float | None = None
    subindices: IceSubIndices
    tariff_risk: TariffRiskSummary
    monthly_kwh: float
    days_observed: int | None = None
    anomaly_total_count: int | None = None
    personal_peak_hour: int | None = None
    personal_peak_kw: float | None = None
    peak_regime: str | None = None
    creg_101_120: CregGoalSummary | None = None
    peak_hours: list[int]
    hourly_curve: list[HourlyCurvePoint]
    anomalies: list[AnomalyEvent]
    end_uses: EndUsesTwoLayers
    recommendations: list[RecommendationItem]


class HouseholdSimulateRequest(BaseModel):
    selected_offer_ids: list[str]


class HouseholdSimulationResponse(BaseModel):
    household_id: str
    selected_offer_ids: list[str]
    saving_kwh_month: float
    saving_cop_month: float
    new_estimated_bill_cop: float
    peak_reduction_kw: float
    collective_mw_if_adopted: float
    projected_ice_score: float = 0.0
    projected_delinquency_probability: float = 0.0


class HouseholdExplainRequest(BaseModel):
    question_key: QuestionKey | None = None
    selected_offer_ids: list[str] = Field(default_factory=list)


class HouseholdExplainResponse(BaseModel):
    household_id: str
    question_key: str
    headline: str
    explanation: str
    key_numbers: dict[str, float | int | str]
