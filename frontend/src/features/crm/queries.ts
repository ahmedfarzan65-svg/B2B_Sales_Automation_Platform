import { useQuery } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { api, wsPath } from "@/lib/api";
import type { Pipeline } from "./types";

export const usePipelines = () => {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "pipelines"],
    queryFn: ({ signal }) => api.list<Pipeline>(wsPath(ws.id, "pipelines"), { page_size: 100 }, signal).then((r) => r.data),
  });
};

export interface Member { user_id: string; name: string; email: string }

export const useMembers = () => {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "members", "list"],
    queryFn: ({ signal }) => api.get<{ members: Member[] }>(wsPath(ws.id, "members"), undefined, signal).then((r) => r.members),
    retry: false,
  });
};
