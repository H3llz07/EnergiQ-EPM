import createClient from "openapi-fetch";
import type { components, paths } from "./schema";

export type DataStatusResponse = components["schemas"]["DataStatusResponse"];
export type DatasetMode = DataStatusResponse["dataset_mode"];
export type HouseholdSummaryItem = components["schemas"]["HouseholdSummaryItem"];
export type RiskLevel = HouseholdSummaryItem["tariff_risk_level"];
export type HouseholdExplainRequest = components["schemas"]["HouseholdExplainRequest"];
export type QuestionKey = NonNullable<HouseholdExplainRequest["question_key"]>;
export type HealthResponse = components["schemas"]["HealthResponse"];
export type WeightSensitivityRow = components["schemas"]["WeightSensitivityRow"];
export type SegmentSilhouetteRow = components["schemas"]["SegmentSilhouetteRow"];
export type PaymentModelSummary = components["schemas"]["PaymentModelSummary"];
export type IceHistogramBin = components["schemas"]["IceHistogramBin"];
export type SegmentSummary = components["schemas"]["SegmentSummary"];
export type RiskDistributionItem = components["schemas"]["RiskDistributionItem"];
export type PortfolioSummaryResponse = components["schemas"]["PortfolioSummaryResponse"];
export type HouseholdListResponse = components["schemas"]["HouseholdListResponse"];
export type CampaignSendHourBin = components["schemas"]["CampaignSendHourBin"];
export type CampaignNotificationItem = components["schemas"]["CampaignNotificationItem"];
export type CampaignStudioResponse = components["schemas"]["CampaignStudioResponse"];
export type ElNinoSimulateRequest = components["schemas"]["ElNinoSimulateRequest"];
export type HourlyElNinoPoint = components["schemas"]["HourlyElNinoPoint"];
export type ConfidenceInterval90 = components["schemas"]["ConfidenceInterval90"];
export type ElNinoSimulationResponse = components["schemas"]["ElNinoSimulationResponse"];
export type IceSubIndices = components["schemas"]["IceSubIndices"];
export type RiskDriverAttribution = components["schemas"]["RiskDriverAttribution"];
export type TariffRiskSummary = components["schemas"]["TariffRiskSummary"];
export type HourlyCurvePoint = components["schemas"]["HourlyCurvePoint"];
export type AnomalyEvent = components["schemas"]["AnomalyEvent"];
export type EndUseLayer1 = components["schemas"]["EndUseLayer1"];
export type EndUseLayer2Range = components["schemas"]["EndUseLayer2Range"];
export type EndUsesTwoLayers = components["schemas"]["EndUsesTwoLayers"];
export type RecommendationItem = components["schemas"]["RecommendationItem"];
export type HouseholdDetailResponse = components["schemas"]["HouseholdDetailResponse"];
export type HouseholdSimulateRequest = components["schemas"]["HouseholdSimulateRequest"];
export type HouseholdSimulationResponse = components["schemas"]["HouseholdSimulationResponse"];
export type HouseholdExplainResponse = components["schemas"]["HouseholdExplainResponse"];

export type HouseholdsQueryParams = NonNullable<
  paths["/api/portfolio/households"]["get"]["parameters"]["query"]
>;
export type CampaignQueryParams = NonNullable<
  paths["/api/portfolio/campaign"]["get"]["parameters"]["query"]
>;

export class ApiError extends Error {
  readonly status: number;
  readonly detail: string;

  constructor(status: number, detail: string) {
    super(detail);
    this.name = "ApiError";
    this.status = status;
    this.detail = detail;
  }
}

export function getApiBaseUrl(): string {
  const configured = import.meta.env.VITE_API_BASE_URL;
  if (typeof configured === "string" && configured.trim().length > 0) {
    return configured.trim().replace(/\/+$/, "");
  }
  return "http://127.0.0.1:8000";
}

function formatErrorDetail(errorPayload: unknown, status: number): string {
  const fallback = `Error del servidor (${status}).`;
  if (!errorPayload || typeof errorPayload !== "object") return fallback;
  const detail = (errorPayload as { detail?: unknown }).detail;
  if (typeof detail === "string" && detail.trim().length > 0) {
    return detail;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const messages = detail
      .map((item) => {
        if (!item || typeof item !== "object") return null;
        const msg = (item as { msg?: unknown }).msg;
        const loc = (item as { loc?: unknown }).loc;
        const field = Array.isArray(loc) ? loc[loc.length - 1] : null;
        if (typeof msg === "string" && field) return `${String(field)}: ${msg}`;
        return typeof msg === "string" ? msg : null;
      })
      .filter((m): m is string => Boolean(m));
    if (messages.length > 0) return messages.join(" · ");
  }
  return fallback;
}

const rawClient = createClient<paths>({
  baseUrl: getApiBaseUrl(),
  headers: {
    Accept: "application/json",
  },
});

function unwrap<T>(result: { data?: T; error?: unknown; response: Response }): T {
  if (result.error !== undefined || !result.response.ok || result.data === undefined) {
    const status = result.response.status || 500;
    throw new ApiError(status, formatErrorDetail(result.error, status));
  }
  return result.data;
}

export const apiClient = {
  async getHealth(signal?: AbortSignal): Promise<HealthResponse> {
    return unwrap(await rawClient.GET("/health", { signal }));
  },

  async getDataStatus(signal?: AbortSignal): Promise<DataStatusResponse> {
    return unwrap(await rawClient.GET("/api/diagnostics/data-status", { signal }));
  },

  async getPortfolioSummary(signal?: AbortSignal): Promise<PortfolioSummaryResponse> {
    return unwrap(await rawClient.GET("/api/portfolio/summary", { signal }));
  },

  async getPortfolioHouseholds(
    params: HouseholdsQueryParams = {},
    signal?: AbortSignal,
  ): Promise<HouseholdListResponse> {
    return unwrap(
      await rawClient.GET("/api/portfolio/households", {
        params: { query: params },
        signal,
      }),
    );
  },

  async getPortfolioCampaign(
    params: CampaignQueryParams = {},
    signal?: AbortSignal,
  ): Promise<CampaignStudioResponse> {
    return unwrap(
      await rawClient.GET("/api/portfolio/campaign", {
        params: { query: params },
        signal,
      }),
    );
  },

  async simulateElNino(
    payload: ElNinoSimulateRequest,
    signal?: AbortSignal,
  ): Promise<ElNinoSimulationResponse> {
    return unwrap(
      await rawClient.POST("/api/portfolio/el-nino/simulate", {
        body: payload,
        signal,
      }),
    );
  },

  async getHouseholdDetail(
    householdId: string,
    signal?: AbortSignal,
  ): Promise<HouseholdDetailResponse> {
    return unwrap(
      await rawClient.GET("/api/households/{household_id}", {
        params: { path: { household_id: householdId } },
        signal,
      }),
    );
  },

  async simulateHousehold(
    householdId: string,
    payload: HouseholdSimulateRequest,
    signal?: AbortSignal,
  ): Promise<HouseholdSimulationResponse> {
    return unwrap(
      await rawClient.POST("/api/households/{household_id}/simulate", {
        params: { path: { household_id: householdId } },
        body: payload,
        signal,
      }),
    );
  },

  async explainHousehold(
    householdId: string,
    payload: HouseholdExplainRequest,
    signal?: AbortSignal,
  ): Promise<HouseholdExplainResponse> {
    return unwrap(
      await rawClient.POST("/api/households/{household_id}/explain", {
        params: { path: { household_id: householdId } },
        body: payload,
        signal,
      }),
    );
  },

  getIceTableCsvUrl(): string {
    return `${getApiBaseUrl()}/api/exports/ice-table.csv`;
  },

  getElNinoCsvUrl(): string {
    return `${getApiBaseUrl()}/api/exports/el-nino.csv`;
  },

  getPortfolioCsvUrl(): string {
    return `${getApiBaseUrl()}/api/exports/portafolio.csv`;
  },

  getCampaignCsvUrl(params: CampaignQueryParams = {}): string {
    const sp = new URLSearchParams();
    if (params.segment) sp.set("segment", params.segment);
    if (params.min_ice !== undefined && params.min_ice !== null) {
      sp.set("min_ice", String(params.min_ice));
    }
    if (params.max_ice !== undefined && params.max_ice !== null) {
      sp.set("max_ice", String(params.max_ice));
    }
    if (params.risk_level) sp.set("risk_level", params.risk_level);
    if (params.search) sp.set("search", params.search);
    if (params.zero_cost_only) sp.set("zero_cost_only", "true");
    if (params.creg_band) sp.set("creg_band", params.creg_band);
    const qs = sp.toString();
    return `${getApiBaseUrl()}/api/exports/campaign.csv${qs ? `?${qs}` : ""}`;
  },
};
