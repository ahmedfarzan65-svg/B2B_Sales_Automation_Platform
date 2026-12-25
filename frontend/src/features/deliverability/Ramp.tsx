import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { useWorkspace } from "@/auth/workspace";
import { ErrorState, LoadingBlock, Panel, SelectField, TextField } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, formatNumber } from "@/lib/format";

interface Projection {
  daily_limit: number;
  warmup_start: number;
  warmup_step: number;
  full_volume_on_day: number | null;
  total: number;
  days: { day: number; date: string; cap: number }[];
}

const whole = (v: string) => (/^\d+$/.test(v) ? Number(v) : undefined);

export function RampPanel({ mailboxes }: { mailboxes: { id: string; email: string }[] }) {
  const ws = useWorkspace();
  const [picked, setPicked] = useState("");
  const [v, setV] = useState({ daily_limit: "", warmup_start: "", warmup_step: "", days: "30" });
  const mailbox = picked || mailboxes[0]?.id;
  const params = {
    days: Math.min(Math.max(whole(v.days) ?? 30, 1), 120),
    daily_limit: whole(v.daily_limit) || undefined,
    warmup_start: whole(v.warmup_start) || undefined,
    warmup_step: whole(v.warmup_step),
  };
  const query = useQuery({
    queryKey: ["ws", ws.id, "deliverability", "ramp", mailbox, params],
    enabled: Boolean(mailbox),
    queryFn: ({ signal }) => api.get<Projection>(wsPath(ws.id, `mailboxes/${mailbox}/ramp`), params, signal),
    placeholderData: keepPreviousData,
  });
  const field = (key: keyof typeof v, label: string, current?: number) => (
    <TextField label={label} inputMode="numeric" value={v[key]} placeholder={current === undefined ? undefined : String(current)}
      onChange={(e) => setV({ ...v, [key]: e.target.value })} />
  );
  const p = query.data;
  return (
    <Panel title="Warm-up ramp projection" description="Daily sending cap by day. Leave a box empty to use the mailbox's own setting. Nothing is saved.">
      {!mailbox ? <p className="text-muted">Connect a mailbox to project its ramp.</p> : (
        <div className="flex flex-col gap-3">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            <SelectField label="Mailbox" className="min-w-0 sm:col-span-2 lg:col-span-2" value={mailbox} onChange={(e) => setPicked(e.target.value)} options={mailboxes.map((m) => ({ value: m.id, label: m.email }))} />
            {field("warmup_start", "Start per day", p?.warmup_start)}
            {field("warmup_step", "Added each day", p?.warmup_step)}
            {field("daily_limit", "Daily limit", p?.daily_limit)}
            {field("days", "Days to show")}
          </div>
          {query.isError ? <ErrorState error={query.error} onRetry={() => void query.refetch()} /> : !p ? <LoadingBlock rows={3} /> : (
            <>
              <p role="status">
                {p.full_volume_on_day === null ? "With no daily increase the limit is never reached." : `Full volume of ${p.daily_limit} a day is reached on day ${p.full_volume_on_day}.`}
                {" "}Up to {formatNumber(p.total)} messages over {p.days.length} days.
              </p>
              <div className="max-h-64 overflow-auto">
                <table className="w-full text-left">
                  <caption className="sr-only">Projected daily cap</caption>
                  <thead><tr className="border-b border-line text-muted"><th scope="col">Day</th><th scope="col">Date</th><th scope="col">Cap</th></tr></thead>
                  <tbody>{p.days.map((d) => (
                    <tr key={d.day} className="border-b border-line"><th scope="row" className="font-normal">{d.day}</th><td>{formatDate(d.date)}</td><td className="tabular">{d.cap}</td></tr>
                  ))}</tbody>
                </table>
              </div>
            </>
          )}
        </div>
      )}
    </Panel>
  );
}
