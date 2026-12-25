import { useQuery } from "@tanstack/react-query";
import { createContext, useContext } from "react";

import { api, wsPath } from "@/lib/api";
import type { Role } from "./session";

export interface SendWindow {
  days: number[];
  start: string;
  end: string;
}
export interface Workspace {
  id: string;
  name: string;
  slug: string;
  workspace_type: "sales_team" | "agency_client" | "individual";
  company_website: string;
  timezone: string;
  default_send_window: SendWindow;
  postal_address: string;
  sender_identity: string;
  retention_days: number;
  session_idle_minutes: number;
  autonomy_tier: string;
  autonomous_enabled: boolean;
  status: string;
  created_at: string;
  current_user_role: Role;
  permissions: string[];
}

export const workspaceKey = (id: string) => ["ws", id, "detail"] as const;

export const useWorkspaceQuery = (id: string) =>
  useQuery({
    queryKey: workspaceKey(id),
    queryFn: ({ signal }) => api.get<Workspace>(wsPath(id), undefined, signal),
  });

export const WorkspaceContext = createContext<Workspace | null>(null);

/** The active workspace. Only inside /app/w/:workspaceId routes. */
export function useWorkspace(): Workspace {
  const ws = useContext(WorkspaceContext);
  if (!ws) throw new Error("useWorkspace needs a workspace route");
  return ws;
}

export function useCan(permission?: string): boolean {
  const ws = useContext(WorkspaceContext);
  return !permission || Boolean(ws?.permissions.includes(permission));
}

const NEEDS: Record<string, string> = {
  "workspace.delete": "Only an owner can do this.",
  "workspace.export": "Only an owner can do this.",
  "audit.export": "Only an owner can do this.",
  "billing.manage": "Only an owner can do this.",
  "members.manage": "Only owners and admins can do this.",
  "workspace.configure": "Only owners and admins can do this.",
};

export const denialReason = (permission: string, role: Role | undefined) =>
  NEEDS[permission] ?? `Your role${role ? ` (${role})` : ""} does not allow this. Ask a workspace admin.`;
