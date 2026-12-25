import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, isApiError, resetCsrf } from "@/lib/api";

export type Role = "owner" | "admin" | "member" | "viewer";

export interface WorkspaceSummary {
  id: string;
  name: string;
  role: Role;
  type: string;
  status: string;
}
export interface Me {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  totp_enabled: boolean;
  is_platform_staff: boolean;
  workspaces: WorkspaceSummary[];
}

export const meKey = ["me"] as const;

/** null = signed out. */
export function useMe() {
  return useQuery({
    queryKey: meKey,
    queryFn: async () => {
      try {
        return await api.get<Me>("/auth/me");
      } catch (e) {
        if (isApiError(e) && (e.status === 401 || e.status === 403)) return null;
        throw e;
      }
    },
    staleTime: 60_000,
  });
}

/** For screens behind RequireAuth. */
export function useUser(): Me {
  const { data } = useMe();
  if (!data) throw new Error("useUser needs a signed-in route");
  return data;
}

export function useSignOut() {
  const qc = useQueryClient();
  return useMutation({
    mutationFn: () => api.post("/auth/logout"),
    onSettled: () => {
      resetCsrf();
      qc.clear();
      window.location.assign("/login");
    },
  });
}
