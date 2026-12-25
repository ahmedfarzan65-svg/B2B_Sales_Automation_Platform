/** Plans, usage against caps, and a sandbox checkout. No card details exist anywhere in this product. */
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useRef } from "react";

import { useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, ErrorState, LoadingBlock, PageHeader, Panel, toast,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, formatMoney, formatNumber, humanize } from "@/lib/format";

interface Plan { code: string; name: string; price_monthly: string; entitlements: Record<string, number> }
interface Usage {
  plan: string | null;
  plan_name: string | null;
  period_start: string;
  meters: { meter: string; used: number; limit: number; remaining: number; percent: number }[];
}

const LABELS: Record<string, string> = {
  emails: "Emails per month", enrichment_usd: "Enrichment spend per month (USD)", ai_tokens: "AI tokens per month", members: "Members", mailboxes: "Mailboxes",
};

export default function Billing() {
  const ws = useWorkspace();
  const usage = useQuery({
    queryKey: ["ws", ws.id, "plan-usage"],
    queryFn: ({ signal }) => api.get<Usage>(wsPath(ws.id, "plans/usage"), undefined, signal),
  });
  const plans = useQuery({ queryKey: ["plans"], queryFn: ({ signal }) => api.get<Plan[]>("/plans", undefined, signal) });
  const keys = [...new Set((plans.data ?? []).flatMap((p) => Object.keys(p.entitlements)))];

  return (
    <>
      <PageHeader title="Plan and billing" description="Caps for this workspace and how much of them is used." />
      <p role="note" className="mb-5 max-w-3xl rounded-control border border-warning/30 bg-warning-soft px-3 py-2 text-warning">
        Sandbox billing. No card details are collected and nothing is ever charged; prices are illustrative.
      </p>
      <div className="flex max-w-4xl flex-col gap-5">
        <Panel flush title="Usage" description={usage.data ? `${usage.data.plan_name ?? "No"} plan, since ${formatDate(usage.data.period_start)}` : undefined}>
          {usage.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
            : usage.isError ? <ErrorState error={usage.error} onRetry={() => void usage.refetch()} />
            : (
              <ul>
                {usage.data.meters.map((m) => (
                  <li key={m.meter} className="border-b border-line px-5 py-3 last:border-0">
                    <div className="flex flex-wrap justify-between gap-2">
                      <span className="font-medium">{LABELS[m.meter] ?? humanize(m.meter)}</span>
                      <span className="tabular">{formatNumber(m.used)} of {formatNumber(m.limit)} <span className="text-muted">({formatNumber(m.remaining)} left)</span></span>
                    </div>
                    <div role="meter" aria-label={LABELS[m.meter] ?? m.meter} aria-valuemin={0} aria-valuemax={m.limit} aria-valuenow={m.used} className="mt-2 h-2 overflow-hidden rounded-full bg-line">
                      <div className={cn("h-full", m.percent >= 100 ? "bg-danger" : m.percent >= 80 ? "bg-warning" : "bg-accent")} style={{ width: `${Math.min(m.percent, 100)}%` }} />
                    </div>
                    {m.percent >= 80 && <p className="mt-1 text-[13px] text-warning">{m.percent >= 100 ? "Limit reached. Further use is blocked until next month." : "Close to the limit."}</p>}
                  </li>
                ))}
              </ul>
            )}
        </Panel>
        <Panel flush title="Plans">
          {plans.isPending ? <div className="p-5"><LoadingBlock rows={4} /></div>
            : plans.isError ? <ErrorState error={plans.error} onRetry={() => void plans.refetch()} />
            : (
              <div className="overflow-x-auto" role="region" aria-label="Plan comparison">
                <table className="w-full min-w-[30rem] text-left">
                  <caption className="sr-only">Plan comparison</caption>
                  <thead>
                    <tr className="border-b border-line">
                      <th scope="col" className="px-5 py-3 text-[13px] font-medium text-muted">Includes</th>
                      {plans.data.map((p) => (
                        <th key={p.code} scope="col" className="px-3 py-3">
                          <span className="block font-serif text-lg">{p.name}</span>
                          <span className="tabular font-normal text-muted">{formatMoney(Number(p.price_monthly))} a month</span>
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {keys.map((k) => (
                      <tr key={k} className="border-b border-line">
                        <th scope="row" className="px-5 py-2 font-normal">{LABELS[k] ?? humanize(k)}</th>
                        {plans.data.map((p) => <td key={p.code} className="px-3 py-2">{formatNumber(p.entitlements[k])}</td>)}
                      </tr>
                    ))}
                    <tr>
                      <th scope="row"><span className="sr-only">Choose</span></th>
                      {plans.data.map((p) => (
                        <td key={p.code} className="px-3 py-3">
                          {p.code === usage.data?.plan ? <Badge tone="accent">Current plan</Badge> : <Choose plan={p} />}
                        </td>
                      ))}
                    </tr>
                  </tbody>
                </table>
              </div>
            )}
        </Panel>
      </div>
    </>
  );
}

function Choose({ plan }: { plan: Plan }) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  // One key per attempt, so a double submit or retry cannot create two sessions.
  const attempt = useRef<string | null>(null);
  return (
    <ConfirmDialog title={`Switch to ${plan.name}?`} confirmLabel="Complete sandbox checkout"
      consequence={<p>This is a sandbox checkout. No card is asked for and no money moves. The new caps apply at once.</p>}
      facts={[["Plan", plan.name], ["Listed price", `${formatMoney(Number(plan.price_monthly))} a month`], ["Charged now", formatMoney(0)]]}
      trigger={<Button size="sm" permission="billing.manage" aria-label={`Choose ${plan.name}`}>Choose</Button>}
      onOpenChange={(open) => { if (open) attempt.current = null; }}
      onConfirm={async () => {
        attempt.current ??= crypto.randomUUID();
        const session = await api.post<{ id: string }>(wsPath(ws.id, "checkout/sandbox"), { plan_code: plan.code, idempotency_key: attempt.current });
        await api.post(wsPath(ws.id, `checkout/sandbox/${session.id}/complete`));
        toast.success(`Now on the ${plan.name} plan`, "Sandbox: nothing was charged.");
        await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
      }} />
  );
}
