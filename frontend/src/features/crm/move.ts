import { useMutation, useQueryClient, type QueryKey } from "@tanstack/react-query";

import { useWorkspace } from "@/auth/workspace";
import { toast } from "@/components/ui";
import { api, errorMessage, wsPath, type Page } from "@/lib/api";
import { celebrate } from "@/lib/celebrate";
import type { Deal, Stage } from "./types";

/** Optimistic stage move; the server refuses if someone else moved the deal first. */
export function useMoveDeal(listKey: QueryKey) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  return useMutation({
    mutationFn: ({ deal, stage }: { deal: Deal; stage: Stage }) =>
      api.patch(wsPath(ws.id, `deals/${deal.id}/stage`), { stage_id: stage.id, expected_stage_id: deal.stage.id, source: "board" }),
    onMutate: async ({ deal, stage }) => {
      await qc.cancelQueries({ queryKey: listKey });
      const previous = qc.getQueryData<Page<Deal>>(listKey);
      if (previous) {
        qc.setQueryData<Page<Deal>>(listKey, { ...previous, data: previous.data.map((d) => (d.id === deal.id ? { ...d, stage } : d)) });
      }
      return { previous };
    },
    onError: (error, _vars, context) => {
      if (context?.previous) qc.setQueryData(listKey, context.previous);
      toast.error("Deal not moved", errorMessage(error));
    },
    onSuccess: (_data, { deal, stage }) => {
      if (stage.kind !== "won" || deal.stage.kind === "won") return;
      celebrate();
      toast.success("Deal won", deal.name);
    },
    onSettled: () => qc.invalidateQueries({ queryKey: ["ws", ws.id] }),
  });
}
