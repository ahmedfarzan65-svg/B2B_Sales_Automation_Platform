import { useQuery } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { api, wsPath } from "@/lib/api";
import type { Job } from "./model";

export function useJob(jobId: string | null | undefined) {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "icp-job", jobId],
    enabled: Boolean(jobId),
    queryFn: ({ signal }) => api.get<Job>(wsPath(ws.id, `icp-jobs/${jobId}`), undefined, signal),
    refetchInterval: (q) => (q.state.data && ["done", "failed"].includes(q.state.data.status) ? false : 1500),
  });
}
