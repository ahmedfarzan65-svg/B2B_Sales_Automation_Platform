import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, ConfirmDialog, ErrorState, FigureStrip, LoadingBlock, PageHeader, Panel, SelectField, StatFigure, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { formatDateTime, humanize } from "@/lib/format";
import { ChipInput } from "../prospecting/ChipInput";
import { EmailBadge, Facts, LeadStatusBadge } from "../prospecting/bits";
import { Timeline } from "../prospecting/Timeline";
import { LEAD_STATUSES, leadName, type Lead } from "../prospecting/types";

export default function LeadDetail() {
  const ws = useWorkspace();
  const { leadId = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const base = `/app/w/${ws.id}`;
  const query = useQuery({
    queryKey: ["ws", ws.id, "leads", leadId],
    queryFn: ({ signal }) => api.get<Lead>(wsPath(ws.id, `leads/${leadId}`), undefined, signal),
  });
  const [tags, setTags] = useState<string[]>();
  const save = useMutation({
    mutationFn: (body: Record<string, unknown>) => api.patch<Lead>(wsPath(ws.id, `leads/${leadId}`), body),
    onSuccess: () => toast.success("Lead updated"),
    onError: (e) => toast.error("Lead not updated", errorMessage(e)),
    onSettled: async () => {
      await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
      setTags(undefined);
    },
  });
  if (query.isPending) return <LoadingBlock rows={8} />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  const l = query.data;
  const canWrite = ws.permissions.includes("leads.write");
  return (
    <>
      <PageHeader title={leadName(l)} back={{ to: `${base}/leads`, label: "Leads" }}
        description={<><LeadStatusBadge status={l.status} /> Added {formatDateTime(l.created_at)} from {humanize(l.source).toLowerCase()}</>}
        actions={
          <ConfirmDialog danger title="Delete this lead?" confirmLabel="Delete lead"
            consequence={<p>It is removed from every list. The contact and company stay.</p>}
            trigger={<Button variant="ghost" permission="leads.delete">Delete</Button>}
            onConfirm={async () => {
              await api.delete(wsPath(ws.id, `leads/${l.id}`));
              toast.success("Lead deleted");
              await qc.invalidateQueries({ queryKey: ["ws", ws.id] });
              await navigate(`${base}/leads`);
            }} />
        } />
      <FigureStrip className="mb-6">
        <StatFigure label="Lead score" value={Math.round(l.score)} note="70% fit, 30% engagement" />
        <StatFigure label="ICP fit" value={Math.round(l.fit_score)} note={l.icp_version_id ? "Scored against your ICP" : "Not scored yet"} />
        <StatFigure label="Engagement" value={Math.round(l.engagement_score)} note="Replies and clicks" />
      </FigureStrip>
      <div className="grid items-start gap-6 lg:grid-cols-[minmax(0,1fr)_22rem]">
        <div className="flex min-w-0 flex-col gap-6">
          <Panel title="Details">
            <Facts items={[
              ["Contact", l.contact ? <Link key="c" className="text-accent hover:underline" to={`${base}/contacts/${l.contact.id}`}>{leadName(l)}</Link> : ""],
              ["Company", l.company ? <Link key="o" className="text-accent hover:underline" to={`${base}/companies/${l.company.id}`}>{l.company.name}</Link> : ""],
              ["Email", l.contact?.email ? <span key="e" className="inline-flex flex-wrap items-center gap-2">{l.contact.email}<EmailBadge status={l.contact.email_status} /></span> : ""],
              ["Job title", l.contact?.job_title], ["Phone", l.contact?.phone], ["Owner", l.owner?.name],
            ]} />
          </Panel>
          <Panel title="Status and tags">
            <div className="flex max-w-lg flex-col gap-4">
              <SelectField label="Status" value={l.status} disabled={!canWrite || save.isPending}
                hint={l.status === "suppressed" ? "This person asked not to be contacted." : undefined}
                options={LEAD_STATUSES.map((s) => ({ value: s, label: humanize(s) }))}
                onChange={(e) => save.mutate({ status: e.target.value })} />
              <ChipInput label="Tags" value={tags ?? l.tags} onChange={setTags} disabled={!canWrite} />
              {tags && <div className="flex gap-2">
                <Button variant="primary" size="sm" loading={save.isPending} onClick={() => save.mutate({ tags })}>Save tags</Button>
                <Button size="sm" variant="ghost" onClick={() => setTags(undefined)}>Discard</Button>
              </div>}
            </div>
          </Panel>
        </div>
        {l.contact && <Panel title="Timeline"><Timeline entity="contact" id={l.contact.id} /></Panel>}
      </div>
    </>
  );
}
