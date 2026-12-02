import {
  createContext,
  useCallback,
  useContext,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import { Outlet } from "react-router";
import { WorkspaceChrome } from "~/components/AppShell";

export interface WorkspaceHeaderMeta {
  title: string;
  subtitle?: string;
  headerActions?: ReactNode;
}

interface WorkspaceShellContextValue {
  isInsideWorkspaceLayout: true;
  setHeaderMeta: (meta: WorkspaceHeaderMeta) => void;
}

const WorkspaceShellContext = createContext<WorkspaceShellContextValue | null>(null);

export function useWorkspaceShell(): WorkspaceShellContextValue | null {
  return useContext(WorkspaceShellContext);
}

export default function WorkspaceLayout() {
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

  const contextValue = useMemo<WorkspaceShellContextValue>(
    () => ({ isInsideWorkspaceLayout: true, setHeaderMeta }),
    [setHeaderMeta],
  );

  return (
    <WorkspaceShellContext.Provider value={contextValue}>
      <WorkspaceChrome
        title={headerMeta.title}
        subtitle={headerMeta.subtitle}
        headerActions={headerMeta.headerActions}
      >
        <Outlet />
      </WorkspaceChrome>
    </WorkspaceShellContext.Provider>
  );
}
