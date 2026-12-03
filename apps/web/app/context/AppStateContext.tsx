import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type Dispatch,
  type ReactNode,
  type SetStateAction,
} from "react";
import { ConceptGlossaryProvider } from "~/components/ConceptGlossary";
import { apiClient, type DataStatusResponse, type DatasetMode } from "~/lib/api/client";

interface AppStateContextValue {
  datasetMode: DatasetMode | null;
  dataStatus: DataStatusResponse | null;
  dataStatusError: string | null;
  lastHouseholdId: string;
  setLastHouseholdId: (id: string) => void;
  lastEpmRoute: string;
  setLastEpmRoute: (route: string) => void;
  sidebarCollapsed: boolean;
  setSidebarCollapsed: Dispatch<SetStateAction<boolean>>;
  introReplayTick: number;
  replayIntro: () => void;
}

const AppStateContext = createContext<AppStateContextValue | null>(null);

interface AppStateProviderProps {
  children: ReactNode;
  initialDataStatus?: DataStatusResponse | null;
  initialDataStatusError?: string | null;
}

export function AppStateProvider({
  children,
  initialDataStatus,
  initialDataStatusError = null,
}: AppStateProviderProps) {
  const [dataStatus, setDataStatus] = useState<DataStatusResponse | null>(
    initialDataStatus ?? null,
  );
  const [dataStatusError, setDataStatusError] = useState<string | null>(initialDataStatusError);
  const [lastHouseholdId, setLastHouseholdId] = useState<string>(
    initialDataStatus?.default_household_id ?? "",
  );
  const [lastEpmRoute, setLastEpmRoute] = useState<string>("/epm");
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(false);
  const [introReplayTick, setIntroReplayTick] = useState<number>(0);

  const replayIntro = useCallback(() => {
    setIntroReplayTick((n) => n + 1);
  }, []);

  useEffect(() => {
    if (dataStatus?.default_household_id && !lastHouseholdId) {
      setLastHouseholdId(dataStatus.default_household_id);
    }
  }, [dataStatus?.default_household_id, lastHouseholdId]);

  useEffect(() => {
    if (initialDataStatus !== undefined) {
      setDataStatus(initialDataStatus);
      setDataStatusError(initialDataStatusError);
      return;
    }
    const controller = new AbortController();
    apiClient
      .getDataStatus(controller.signal)
      .then((status) => {
        setDataStatus(status);
        setDataStatusError(null);
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        const message =
          error instanceof Error ? error.message : "No fue posible consultar el estado del dataset.";
        setDataStatusError(message);
      });

    return () => controller.abort();
  }, [initialDataStatus, initialDataStatusError]);

  const value = useMemo<AppStateContextValue>(
    () => ({
      datasetMode: dataStatus?.dataset_mode ?? null,
      dataStatus,
      dataStatusError,
      lastHouseholdId,
      setLastHouseholdId,
      lastEpmRoute,
      setLastEpmRoute,
      sidebarCollapsed,
      setSidebarCollapsed,
      introReplayTick,
      replayIntro,
    }),
    [
      dataStatus,
      dataStatusError,
      lastHouseholdId,
      lastEpmRoute,
      sidebarCollapsed,
      introReplayTick,
      replayIntro,
    ],
  );

  return (
    <AppStateContext.Provider value={value}>
      <ConceptGlossaryProvider>{children}</ConceptGlossaryProvider>
    </AppStateContext.Provider>
  );
}

export function useAppState(): AppStateContextValue {
  const ctx = useContext(AppStateContext);
  if (!ctx) {
    throw new Error("useAppState must be used within AppStateProvider");
  }
  return ctx;
}
