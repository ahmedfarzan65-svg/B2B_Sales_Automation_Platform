import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useEffect } from "react";
import { Link, Outlet, useLocation, useNavigation, useParams } from "react-router";

import { useWorkspaceQuery, WorkspaceContext } from "@/auth/workspace";
import { Button, EmptyState, ErrorState, LoadingBlock } from "@/components/ui";
import { isApiError } from "@/lib/api";
import { CommandPalette } from "./CommandPalette";
import { rememberWorkspace } from "./paths";
import { SidebarNav } from "./Sidebar";
import { TopBar } from "./TopBar";
import { useShell } from "./ui";

export function WorkspaceShell() {
  const { workspaceId = "" } = useParams();
  const query = useWorkspaceQuery(workspaceId);
  const loadingRoute = useNavigation().state === "loading";
  // The section, not the full path: opening a record must not replay the entrance or reset the list beside it.
  const section = useLocation().pathname.split("/")[3] ?? "";
  const { navOpen, setNavOpen } = useShell();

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
      <a href="#content" className="sr-only focus:not-sr-only focus:fixed focus:left-3 focus:top-3 focus:z-60 focus:rounded-control focus:bg-surface focus:px-3 focus:py-2 focus:shadow-overlay">
        Skip to content
      </a>
      <aside className="fixed inset-y-0 left-0 z-30 hidden w-60 lg:block"><SidebarNav /></aside>
      <D.Root open={navOpen} onOpenChange={setNavOpen}>
        <D.Portal>
          <D.Overlay className="anim-fade fixed inset-0 z-40 bg-navy/45" />
          <D.Content className="anim-left fixed inset-y-0 left-0 z-50 w-64 max-w-[85vw]">
            <D.Title className="sr-only">Navigation</D.Title>
            <D.Description className="sr-only">Workspace screens</D.Description>
            <SidebarNav onNavigate={() => setNavOpen(false)} />
            <D.Close asChild>
              <Button variant="ghost" size="icon" className="on-navy absolute right-2 top-2.5 text-white hover:bg-navy-raised" aria-label="Close navigation"><X /></Button>
            </D.Close>
          </D.Content>
        </D.Portal>
      </D.Root>
      <div className="flex min-h-screen min-w-0 flex-col lg:pl-60">
        <TopBar />
        {loadingRoute && <div role="status" aria-label="Loading screen" className="h-0.5 animate-pulse bg-accent" />}
        {query.data.status === "suspended" && (
          <p role="alert" className="border-b border-warning/30 bg-warning-soft px-5 py-2 text-warning">
            This workspace is suspended and read-only until support reactivates it.
          </p>
        )}
        <main id="content" className="mx-auto w-full min-w-0 max-w-[1400px] flex-1 px-4 py-6 sm:px-6 lg:px-8">
          <div key={section} className="anim-rise">
            <Outlet />
          </div>
        </main>
      </div>
      <CommandPalette />
    </WorkspaceContext.Provider>
  );
}
