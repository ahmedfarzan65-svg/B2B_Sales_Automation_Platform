import { AppShell } from "@astryxdesign/core/AppShell";
import { useEffect } from "react";
import { Link, Outlet, useLocation, useNavigation, useParams } from "react-router";

import { useWorkspaceQuery, WorkspaceContext } from "@/auth/workspace";
import { Button, EmptyState, ErrorState, LoadingBlock } from "@/components/ui";
import { isApiError } from "@/lib/api";
import { CommandPalette } from "./CommandPalette";
import { rememberWorkspace } from "./paths";
import { PhoneNav, SidebarNav } from "./Sidebar";
import { TopBar } from "./TopBar";

export function WorkspaceShell() {
  const { workspaceId = "" } = useParams();
  const query = useWorkspaceQuery(workspaceId);
  const loadingRoute = useNavigation().state === "loading";
  // The section, not the full path: opening a record must not replay the entrance or reset the list beside it.
  const section = useLocation().pathname.split("/")[3] ?? "";

  useEffect(() => {
    if (query.data) rememberWorkspace(query.data.id);
  }, [query.data]);

  if (query.isPending) return <div className="mx-auto max-w-3xl p-8"><LoadingBlock label="Opening workspace" /></div>;
  if (query.isError) {
    return isApiError(query.error) && query.error.status === 404 ? (
      <EmptyState title="Workspace not available" description="It does not exist, or you are no longer a member."
        action={<Button asChild variant="primary"><Link to="/app">Go to your workspaces</Link></Button>} />
    ) : <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  }

  return (
    // Keyed so no local state survives a workspace switch.
    <WorkspaceContext.Provider key={query.data.id} value={query.data}>
      <AppShell sideNav={<SidebarNav />} mobileNav={<PhoneNav />} topNav={<TopBar />} height="auto" variant="elevated">
        {loadingRoute && <div role="status" aria-label="Loading screen" className="h-0.5 animate-pulse bg-accent" />}
        {query.data.status === "suspended" && (
          <p role="alert" className="border-b border-warning/30 bg-warning-soft px-5 py-2 text-warning">
            This workspace is suspended and read-only until support reactivates it.
          </p>
        )}
        <div id="content" className="mx-auto w-full min-w-0 max-w-[1400px] px-4 py-6 sm:px-6 lg:px-8">
          <div key={section} className="anim-rise">
            <Outlet />
          </div>
        </div>
      </AppShell>
      <CommandPalette />
    </WorkspaceContext.Provider>
  );
}
