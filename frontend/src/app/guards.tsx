import { useQueryClient } from "@tanstack/react-query";
import { useEffect } from "react";
import { Navigate, Outlet, useLocation } from "react-router";

import { meKey, useMe } from "@/auth/session";
import { setUnauthorizedHandler } from "@/lib/api";
import { ErrorState, LoadingBlock } from "@/components/ui";
import { lastWorkspace, workspaceHref } from "./paths";

export function SessionBoundary() {
  const qc = useQueryClient();
  useEffect(() => {
    setUnauthorizedHandler(() => qc.setQueryData(meKey, null));
    return () => setUnauthorizedHandler(null);
  }, [qc]);
  return <Outlet />;
}

export function RequireAuth() {
  const me = useMe();
  const location = useLocation();
  if (me.isPending) return <div className="mx-auto max-w-md p-8"><LoadingBlock label="Checking your session" /></div>;
  if (me.isError) return <ErrorState error={me.error} onRetry={() => void me.refetch()} />;
  if (!me.data) {
    const next = location.pathname + location.search;
    return <Navigate to={`/login?next=${encodeURIComponent(next)}`} replace />;
  }
  return <Outlet />;
}

/** /app: last used workspace, else the first, else onboarding. */
export function AppIndex() {
  const { data } = useMe();
  const list = data?.workspaces ?? [];
  const target = list.find((w) => w.id === lastWorkspace()) ?? list[0];
  return <Navigate to={target ? workspaceHref(target.id) : "/onboarding"} replace />;
}
