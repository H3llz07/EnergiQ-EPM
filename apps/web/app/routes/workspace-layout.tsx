import { Outlet } from "react-router";
import { WorkspaceChrome } from "~/components/AppShell";
import { WorkspaceShellProvider, useWorkspaceShell } from "~/context/WorkspaceShellContext";

function WorkspaceLayoutInner() {
  const shell = useWorkspaceShell();
  const headerMeta = shell?.headerMeta ?? { title: "EnergiQ — Panel EPM" };

  return (
    <WorkspaceChrome
      title={headerMeta.title}
      subtitle={headerMeta.subtitle}
      headerActions={headerMeta.headerActions}
    >
      <Outlet />
    </WorkspaceChrome>
  );
}

export default function WorkspaceLayout() {
  return (
    <WorkspaceShellProvider>
      <WorkspaceLayoutInner />
    </WorkspaceShellProvider>
  );
}
