import { Badge, type Tone } from "@/components/ui";
import { formatDateTime, formatNumber, humanize } from "@/lib/format";
import type { EmailStatus, LeadStatus, Provenance } from "./types";
import { safeUrl } from "./utils";

const EMAIL_TONE: Record<EmailStatus, Tone> = { valid: "success", risky: "warning", invalid: "danger", unknown: "neutral" };
const EMAIL_LABEL: Record<EmailStatus, string> = { valid: "Verified", risky: "Risky", invalid: "Invalid", unknown: "Not checked" };
export const EmailBadge = ({ status }: { status: EmailStatus }) =>
  <Badge tone={EMAIL_TONE[status]}>{EMAIL_LABEL[status]}</Badge>;

/** Email in a table cell. The status tag comes first, so a long address or a narrow screen never hides it. */
export const EmailWithStatus = ({ email, status }: { email: string; status: EmailStatus }) => (
  <span className="flex items-center gap-2">
    <span className="w-24 shrink-0"><EmailBadge status={status} /></span>
    <span className="max-w-64 truncate" title={email}>{email}</span>
  </span>
);

const LEAD_TONE: Record<LeadStatus, Tone> = {
  new: "neutral", contacted: "accent", replied: "accent", won: "success", lost: "warning", suppressed: "danger",
};
export const LeadStatusBadge = ({ status }: { status: LeadStatus }) =>
  <Badge tone={LEAD_TONE[status]}>{humanize(status)}</Badge>;

/** A 0-100 score as a figure with a thin rule showing the proportion. */
export function Score({ value, label = "Score" }: { value: number; label?: string }) {
  const n = Math.round(Math.max(0, Math.min(100, value)));
  return (
    <span className="inline-flex items-center gap-2" title={`${label} ${n} of 100`}>
      <span className="tabular w-7 text-right font-medium">{n}</span>
      <span aria-hidden className="h-1.5 w-14 overflow-hidden rounded-control bg-line">
        <span className="block h-full bg-accent" style={{ width: `${n}%` }} />
      </span>
    </span>
  );
}

export function ProvenanceTable({ rows }: { rows: Provenance[] }) {
  if (!rows.length) return <p className="text-muted">No source records yet. Enrich or edit the record to add one.</p>;
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-xl text-left">
        <caption className="sr-only">Where each value came from</caption>
        <thead>
          <tr className="border-b border-line text-[13px] text-muted">
            {["Field", "Source", "Confidence", "Retrieved"].map((h) => (
              <th key={h} scope="col" className="py-2 pr-4 font-medium">{h}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={`${r.field}-${r.retrieved_at}-${i}`} className="border-b border-line last:border-0">
              <td className="py-2 pr-4">{humanize(r.field)}</td>
              <td className="py-2 pr-4">
                <span className="mr-2">{r.provider.replace(/-sandbox$/, "")}</span>
                {r.sandbox && <Badge tone="warning">Sandbox</Badge>}
                {safeUrl(r.source_url) && (
                  <a className="ml-2 text-accent hover:underline" href={safeUrl(r.source_url)} target="_blank" rel="noreferrer noopener">Source</a>
                )}
              </td>
              <td className="tabular py-2 pr-4">{formatNumber(Math.round(r.confidence * 100))}%</td>
              <td className="py-2 pr-4 text-muted">{formatDateTime(r.retrieved_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Label and value pairs. */
export function Facts({ items }: { items: (readonly [string, React.ReactNode])[] }) {
  return (
    <dl className="grid gap-x-8 gap-y-3 sm:grid-cols-2">
      {items.map(([k, v]) => (
        <div key={k} className="min-w-0">
          <dt className="text-[13px] text-muted">{k}</dt>
          <dd className="break-words">{v === "" || v === null || v === undefined ? <span className="text-muted">Not known</span> : v}</dd>
        </div>
      ))}
    </dl>
  );
}
