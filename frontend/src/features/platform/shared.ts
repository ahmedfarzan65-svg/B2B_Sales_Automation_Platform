import { useQuery } from "@tanstack/react-query";

import { api } from "@/lib/api";

export interface WorkspaceRow {
  id: string;
  name: string;
  status: string;
  workspace_type: string;
  created_at: string;
  members: number;
  plan: string | null;
  usage: { meter: string; used: number; limit: number }[];
}

/** Reads need any active staff member; most writes need the admin staff role. */
export function useAdminReason() {
  const me = useQuery({ queryKey: ["platform", "me"], queryFn: () => api.get<{ staff_role: string }>("/platform/me") });
  return me.data?.staff_role === "admin" ? undefined : "This action needs a platform administrator.";
}

export const useWorkspaceOptions = (q: string) =>
  useQuery({
    queryKey: ["platform", "workspaces", "options", q],
    queryFn: ({ signal }) => api.list<WorkspaceRow>("/platform/workspaces", { q, page_size: 200 }, signal).then((r) => r.data),
  });
