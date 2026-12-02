import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";

export interface WorkspaceHeaderMeta {
  title: string;
  subtitle?: string;
  headerActions?: ReactNode;
}

export interface WorkspaceShellContextValue {
  isInsideWorkspaceLayout: true;
  headerMeta: WorkspaceHeaderMeta;
  setHeaderMeta: (meta: WorkspaceHeaderMeta) => void;
}

const WorkspaceShellContext = createContext<WorkspaceShellContextValue | null>(null);

export function WorkspaceShellProvider({ children }: { children: ReactNode }) {
  const [headerMeta, setHeaderMetaState] = useState<WorkspaceHeaderMeta>({
    title: "EnergiQ — Panel EPM",
  });

  const setHeaderMeta = useCallback((meta: WorkspaceHeaderMeta) => {
    setHeaderMetaState((prev) => {
      if (
        prev.title === meta.title &&
        prev.subtitle === meta.subtitle &&
        prev.headerActions === meta.headerActions
      ) {
        return prev;
      }
      return meta;
    });
  }, []);

  const value = useMemo<WorkspaceShellContextValue>(
    () => ({ isInsideWorkspaceLayout: true, headerMeta, setHeaderMeta }),
    [headerMeta, setHeaderMeta],
  );

  return <WorkspaceShellContext.Provider value={value}>{children}</WorkspaceShellContext.Provider>;
}

export function useWorkspaceShell(): WorkspaceShellContextValue | null {
  return useContext(WorkspaceShellContext);
}
