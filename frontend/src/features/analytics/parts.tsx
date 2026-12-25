/** Charts with a table alternative. One teal series per plot, so identity never depends on colour. */
import { useState } from "react";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";

import { Button, chartAxis, chartGrid, chartTooltip } from "@/components/ui";
import { motionAllowed } from "@/lib/motion";
import { formatDate, formatNumber, humanize } from "@/lib/format";
import type { Daily, FunnelData } from "./types";

export function SimpleTable({ label, columns, rows }: {
  label: string;
  columns: { key: string; label: string; numeric?: boolean }[];
  rows: Record<string, string | number | null>[];
}) {
  return (
    <div className="max-h-96 overflow-auto" role="region" aria-label={`${label} table`}
      // Keyboard users must be able to scroll a wide or long table.
      // eslint-disable-next-line jsx-a11y/no-noninteractive-tabindex
      tabIndex={0}>
      <table className="w-full text-left">
        <caption className="sr-only">{label}</caption>
        <thead className="sticky top-0 bg-paper">
          <tr className="border-b border-line text-[13px] text-muted">
            {columns.map((c) => <th key={c.key} scope="col" className={`px-3 py-2 font-medium ${c.numeric ? "text-right" : ""}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, i) => (
            <tr key={i} className="border-b border-line last:border-0">
              {columns.map((c) => {
                const v = row[c.key];
                return <td key={c.key} className={`px-3 py-2 ${c.numeric ? "text-right" : ""}`}>{typeof v === "number" ? formatNumber(v) : (v ?? "–")}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const SERIES = [["sent", "Sent"], ["replied", "Replies"], ["bounced", "Bounces"]] as const;

/** Small multiples: each measure keeps its own scale instead of being squashed or double-axed. */
export function DailyChart({ daily, compact }: { daily: Daily[]; compact?: boolean }) {
  const [table, setTable] = useState(false);
  if (daily.every((d) => !d.sent && !d.replied && !d.bounced)) {
    return <p className="text-muted">Nothing was sent in this period. Launch a campaign to see daily activity.</p>;
  }
  const shown = compact ? SERIES.slice(0, 1) : SERIES;
  return (
    <div>
      <div className="mb-2 flex justify-end">
        <Button size="sm" variant="link" aria-pressed={table} onClick={() => setTable((v) => !v)}>{table ? "Show chart" : "Show as table"}</Button>
      </div>
      {table ? (
        <SimpleTable label="Daily sending" rows={daily.map((d) => ({ ...d, date: formatDate(d.date) }))}
          columns={[{ key: "date", label: "Date" }, ...SERIES.map(([key, label]) => ({ key, label, numeric: true }))]} />
      ) : shown.map(([key, label]) => (
        <figure key={key} className="mb-3 last:mb-0">
          <figcaption className="text-[13px] font-medium">{label} per day</figcaption>
          <div className="h-32" aria-hidden>
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={daily} margin={{ top: 4, right: 4, bottom: 0, left: -20 }}>
                <CartesianGrid {...chartGrid} />
                <XAxis dataKey="date" {...chartAxis} tickFormatter={(v: string) => v.slice(5)} minTickGap={24} />
                <YAxis {...chartAxis} axisLine={false} allowDecimals={false} />
                <Tooltip {...chartTooltip} cursor={{ fill: "var(--color-accent-muted)" }} labelFormatter={(v) => formatDate(String(v))} />
                <Bar dataKey={key} name={label} fill="var(--color-accent)" radius={[4, 4, 0, 0]} isAnimationActive={motionAllowed()} animationDuration={700} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </figure>
      ))}
    </div>
  );
}

/** Labelled horizontal bars; the numbers are real text, so no separate table is needed. */
export function Bars({ label, rows, unit = "" }: {
  label: string;
  rows: { key: string; label: string; value: number; note?: string }[];
  unit?: string;
}) {
  const max = Math.max(...rows.map((r) => r.value), 0);
  return (
    <ul aria-label={label} className="flex flex-col gap-2">
      {rows.map((r) => (
        <li key={r.key} className="grid grid-cols-[minmax(5rem,11rem)_minmax(0,1fr)] items-center gap-3">
          <span className="truncate" title={r.label}>{r.label}</span>
          <span className="flex min-w-0 items-center gap-2">
            <span aria-hidden className="h-4 rounded-r-control bg-accent" style={{ width: `${max ? (r.value / max) * 60 : 0}%`, minWidth: r.value ? 2 : 0 }} />
            <span className="tabular whitespace-nowrap font-medium">{formatNumber(r.value)}{unit}</span>
            {r.note && <span className="text-[13px] text-muted">{r.note}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}

export function FunnelBars({ data }: { data: FunnelData }) {
  return (
    <>
      <Bars label="Funnel" rows={data.stages.map((s) => ({ key: s.key, label: s.label, value: s.count, note: s.conversion == null ? undefined : `${s.conversion}% of previous step` }))} />
      <p className="mt-3 text-[13px] text-muted">{formatNumber(data.lost)} lost, {formatNumber(data.suppressed)} suppressed.</p>
    </>
  );
}

export const columnLabel = (key: string) => humanize(key);
