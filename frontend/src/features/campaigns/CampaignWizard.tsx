import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowDown, ArrowUp, Check, Trash2 } from "lucide-react";
import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router";

import { useWorkspace, type SendWindow } from "@/auth/workspace";
import {
  Badge, Button, Checkbox, CheckboxField, EmptyState, ErrorState, FormError, LoadingBlock, Menu, MenuItem, PageHeader, Panel,
  SelectField, TextareaField, TextField,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatNumber, humanize } from "@/lib/format";
import { timezoneOptions } from "../onboarding/timezones";
import { MessageFields } from "../templates/MessageFields";
import { defaultData, linearSteps, NODE_LABEL } from "./graph";
import type { CampaignDetail, LeadListRow, MailboxOption, NodeType } from "./types";

interface Step { key: number; type: NodeType; data: Record<string, unknown> }
interface Draft {
  name: string;
  audience_list: string;
  mailbox_ids: string[];
  steps: Step[];
  send_window: SendWindow;
  timezone: string;
  cooldown_days: number;
  track_opens: boolean;
  track_clicks: boolean;
}

const STAGES = ["Audience", "Mailboxes", "Messages", "Schedule"] as const;
const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const LINEAR: NodeType[] = ["email", "wait", "sms", "linkedin_task", "call_task"];
let seq = 0;
const step = (type: NodeType, data = defaultData(type)): Step => ({ key: ++seq, type, data });

function stepsProblem(steps: Step[]) {
  if (!steps.some((s) => s.type !== "wait")) return "Add at least one message or task.";
  for (const [i, s] of steps.entries()) {
    const filled = (k: string) => typeof s.data[k] === "string" && (s.data[k]).trim() !== "";
    const n = `Step ${i + 1}`;
    if (s.type === "email" && !s.data.template_id && !filled("body")) return `${n} needs a message.`;
    if (s.type === "email" && i === 0 && !s.data.template_id && !filled("subject")) return "The first email needs a subject.";
    if (s.type === "sms" && !filled("body")) return `${n} needs a message.`;
    if ((s.type === "linkedin_task" || s.type === "call_task") && !filled("title")) return `${n} needs a title.`;
    if (s.type === "wait" && !(Number(s.data.days) > 0 && Number(s.data.days) <= 90)) return `${n} needs between 1 and 90 days.`;
  }
  return null;
}

export default function CampaignWizard() {
  const ws = useWorkspace();
  const { campaignId } = useParams();
  const query = useQuery({
    queryKey: ["ws", ws.id, "campaigns", campaignId],
    queryFn: ({ signal }) => api.get<CampaignDetail>(wsPath(ws.id, `campaigns/${campaignId}`), undefined, signal),
    enabled: Boolean(campaignId),
  });
  if (campaignId && query.isPending) return <LoadingBlock label="Loading campaign" />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  if (query.data && !["draft", "paused", "scheduled"].includes(query.data.status)) {
    return (
      <EmptyState title="This campaign cannot be edited now" description={`It is ${query.data.status}. Pause it to make changes.`}
        action={<Button asChild variant="primary"><Link to={`/app/w/${ws.id}/campaigns/${query.data.id}`}>Open campaign</Link></Button>} />
    );
  }
  return <Wizard existing={query.data} />;
}

function Wizard({ existing }: { existing?: CampaignDetail }) {
  const ws = useWorkspace();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const existingSteps = existing ? linearSteps(existing.graph) : null;
  const branching = Boolean(existing) && existingSteps === null;
  const launched = Boolean(existing) && existing!.status !== "draft";
  const [id, setId] = useState(existing?.id);
  const [stage, setStage] = useState(0);
  const [stepsDirty, setStepsDirty] = useState(false);
  const [stepsSaved, setStepsSaved] = useState(Boolean(existingSteps?.length));
  const [draft, setDraft] = useState<Draft>(() => ({
    name: existing?.name ?? "",
    audience_list: existing?.audience_list ?? "",
    mailbox_ids: existing?.mailbox_ids ?? [],
    steps: existingSteps?.length ? existingSteps.map((n) => step(n.type, n.data)) : [step("email"), step("wait"), step("email")],
    send_window: existing?.send_window ?? ws.default_send_window,
    timezone: existing?.timezone ?? ws.timezone,
    cooldown_days: existing?.cooldown_days ?? 30,
    track_opens: existing?.track_opens ?? false,
    track_clicks: existing?.track_clicks ?? false,
  }));
  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }));
  const setSteps = (steps: Step[]) => { patch({ steps }); setStepsDirty(true); };

  const lists = useQuery({
    queryKey: ["ws", ws.id, "lists", "options"],
    queryFn: ({ signal }) => api.list<LeadListRow>(wsPath(ws.id, "lists"), { page_size: 200 }, signal),
  });
  const mailboxes = useQuery({
    queryKey: ["ws", ws.id, "mailboxes", "options"],
    queryFn: ({ signal }) => api.list<MailboxOption>(wsPath(ws.id, "mailboxes"), { page_size: 200 }, signal),
  });
  const list = lists.data?.data.find((l) => l.id === draft.audience_list);
  const active = (mailboxes.data?.data ?? []).filter((m) => m.status === "active");

  const problem = [
    !draft.name.trim() ? "Give the campaign a name." : !draft.audience_list ? "Choose a lead list." : null,
    !active.some((m) => draft.mailbox_ids.includes(m.id)) ? "Choose at least one active mailbox." : null,
    branching ? null : stepsProblem(draft.steps),
    !draft.send_window.days.length ? "Choose at least one sending day."
      : draft.send_window.start >= draft.send_window.end ? "The start time must be before the end time." : null,
  ][stage];

  const save = useMutation({
    mutationFn: async () => {
      const body: Record<string, unknown> = {
        name: draft.name.trim(), mailbox_ids: draft.mailbox_ids, send_window: draft.send_window, timezone: draft.timezone,
        cooldown_days: draft.cooldown_days, track_opens: draft.track_opens, track_clicks: draft.track_clicks,
      };
      if (!launched) body.audience_list = draft.audience_list || null;
      if (!branching && stage === 2 && (stepsDirty || !stepsSaved)) body.steps = draft.steps.map((s) => ({ ...s.data, type: s.type }));
      if (id) return api.patch<CampaignDetail>(wsPath(ws.id, `campaigns/${id}`), body);
      return api.post<CampaignDetail>(wsPath(ws.id, "campaigns"), body);
    },
    onSuccess: async (c) => {
      setId(c.id);
      setStepsDirty(false);
      if (stage === 2) setStepsSaved(true);
      await qc.invalidateQueries({ queryKey: ["ws", ws.id, "campaigns"] });
      if (stage === STAGES.length - 1) void navigate(`/app/w/${ws.id}/campaigns/${c.id}/review`);
      else setStage(stage + 1);
    },
  });

  return (
    <>
      <PageHeader title={existing ? `Edit ${existing.name}` : "New campaign"} back={{ to: `/app/w/${ws.id}/campaigns`, label: "Campaigns" }}
        description="Each step is saved as a draft when you continue. Nothing is sent from this screen." />
      <ol className="mb-6 flex flex-wrap gap-x-6 gap-y-2" aria-label="Progress">
        {STAGES.map((s, i) => (
          <li key={s}>
            <button type="button" disabled={i > stage} aria-current={i === stage ? "step" : undefined} onClick={() => setStage(i)}
              className={cn("flex items-center gap-2", i === stage ? "font-medium" : "text-muted")}>
              <span className={cn("grid size-6 place-items-center rounded-full border text-xs",
                i < stage ? "border-accent bg-accent text-on-accent" : i === stage ? "border-accent text-accent" : "border-line-strong")}>
                {i < stage ? <Check className="size-3.5" aria-hidden /> : i + 1}
              </span>
              {s}
            </button>
          </li>
        ))}
      </ol>

      <form className="flex max-w-3xl flex-col gap-4" onSubmit={(e) => { e.preventDefault(); if (!problem) save.mutate(); }}>
        {stage === 0 && (
          <Panel title="Name and audience">
            <div className="flex flex-col gap-4">
              <TextField label="Campaign name" maxLength={140} value={draft.name} onChange={(e) => patch({ name: e.target.value })} />
              {lists.isPending ? <LoadingBlock rows={2} /> : lists.error ? <ErrorState error={lists.error} onRetry={() => void lists.refetch()} /> :
                lists.data.data.length === 0 ? (
                  <EmptyState className="px-0 py-2" title="No lead lists" description="A campaign needs a list of leads."
                    action={<Button asChild><Link to={`/app/w/${ws.id}/lists`}>Create a list</Link></Button>} />
                ) : (
                  <SelectField label="Lead list" value={draft.audience_list} disabled={launched}
                    hint={launched ? "The audience cannot change after launch." : list ? `${formatNumber(list.lead_count)} leads` : undefined}
                    error={list?.flagged_purchased ? "This list is marked as bought or scraped and cannot be emailed." : undefined}
                    onChange={(e) => patch({ audience_list: e.target.value })}
                    options={[{ value: "", label: "Choose a list" }, ...lists.data.data.map((l) => ({ value: l.id, label: `${l.name} (${l.lead_count})` }))]} />
                )}
            </div>
          </Panel>
        )}
        {stage === 1 && (
          <Panel title="Sending mailboxes" description="Recipients are rotated across the mailboxes you choose.">
            {mailboxes.isPending ? <LoadingBlock rows={3} /> : mailboxes.error ? <ErrorState error={mailboxes.error} onRetry={() => void mailboxes.refetch()} /> :
              active.length === 0 ? (
                <EmptyState className="px-0 py-2" title="No active mailbox" description="Connect or resume a mailbox to send from."
                  action={<Button asChild><Link to={`/app/w/${ws.id}/settings/mailboxes`}>Manage mailboxes</Link></Button>} />
              ) : (
                <ul className="divide-y divide-line">
                  {active.map((m) => (
                    <li key={m.id} className="flex flex-wrap items-center gap-3 py-2.5">
                      <Checkbox id={`mb-${m.id}`} checked={draft.mailbox_ids.includes(m.id)}
                        onCheckedChange={(v) => patch({ mailbox_ids: v === true ? [...draft.mailbox_ids, m.id] : draft.mailbox_ids.filter((x) => x !== m.id) })} />
                      <label htmlFor={`mb-${m.id}`} className="min-w-0 flex-1 break-all font-medium">{m.email}</label>
                      {m.provider === "sandbox" && <Badge>Sandbox</Badge>}
                      {m.domain_authenticated === false && <Badge tone="danger">Domain checks fail</Badge>}
                      {m.domain_authenticated === null && <Badge tone="warning">Domain not checked</Badge>}
                      <span className="tabular text-[13px] text-muted">{m.todays_cap} today</span>
                    </li>
                  ))}
                </ul>
              )}
          </Panel>
        )}
        {stage === 2 && (branching ? (
          <Panel title="Messages">
            <p>This sequence has branches, so it is edited on the canvas.</p>
            <Button asChild className="mt-3"><Link to={`/app/w/${ws.id}/campaigns/${existing!.id}/sequence`}>Open the canvas</Link></Button>
          </Panel>
        ) : (
          <>
            <p className="text-muted">Steps run from top to bottom. Add branches and variants on the canvas after saving.</p>
            <ol className="flex flex-col gap-3">
              {draft.steps.map((s, i) => {
                const update = (data: Record<string, unknown>) => setSteps(draft.steps.map((x) => (x.key === s.key ? { ...x, data: { ...x.data, ...data } } : x)));
                const move = (to: number) => {
                  const next = [...draft.steps];
                  [next[i], next[to]] = [next[to]!, next[i]!];
                  setSteps(next);
                };
                const text = (k: string) => (typeof s.data[k] === "string" ? (s.data[k]) : "");
                return (
                  <li key={s.key} className="rounded-panel border border-line bg-surface p-4">
                    <div className="mb-3 flex items-center gap-2">
                      <h2 className="flex-1 text-[17px]">{i + 1}. {NODE_LABEL[s.type]}</h2>
                      <Button size="icon" variant="ghost" aria-label={`Move step ${i + 1} up`} disabled={i === 0} onClick={() => move(i - 1)}><ArrowUp /></Button>
                      <Button size="icon" variant="ghost" aria-label={`Move step ${i + 1} down`} disabled={i === draft.steps.length - 1} onClick={() => move(i + 1)}><ArrowDown /></Button>
                      <Button size="icon" variant="ghost" aria-label={`Remove step ${i + 1}`} onClick={() => setSteps(draft.steps.filter((x) => x.key !== s.key))}><Trash2 /></Button>
                    </div>
                    {s.type === "email" && (s.data.template_id
                      ? <p className="text-muted">Uses a saved template. Change it on the canvas.</p>
                      : <MessageFields subject={text("subject")} body={text("body")} rows={6} onChange={update}
                          subjectHint={i > 0 ? "Leave empty to reply in the same thread." : undefined} />)}
                    {s.type === "wait" && <TextField label="Days to wait" type="number" min={1} max={90} value={String(s.data.days ?? "")}
                      onChange={(e) => update({ days: e.target.value === "" ? "" : Number(e.target.value) })} />}
                    {s.type === "sms" && <TextareaField label="SMS message" maxLength={1400} value={text("body")} onChange={(e) => update({ body: e.target.value })}
                      hint="Only contacts with SMS consent receive it." />}
                    {(s.type === "linkedin_task" || s.type === "call_task") && <TextField label="Task title" maxLength={200} value={text("title")} onChange={(e) => update({ title: e.target.value })} />}
                  </li>
                );
              })}
            </ol>
            <div>
              <Menu trigger={<Button>Add step</Button>}>
                {LINEAR.map((t) => <MenuItem key={t} onSelect={() => setSteps([...draft.steps, step(t)])}>{humanize(NODE_LABEL[t])}</MenuItem>)}
              </Menu>
            </div>
          </>
        ))}
        {stage === 3 && (
          <Panel title="Schedule and tracking">
            <div className="flex flex-col gap-4">
              <fieldset>
                <legend className="mb-1.5 font-medium">Sending days</legend>
                <div className="flex flex-wrap gap-2">
                  {DAYS.map((d, i) => {
                    const on = draft.send_window.days.includes(i);
                    return (
                      <button key={d} type="button" aria-pressed={on}
                        onClick={() => patch({ send_window: { ...draft.send_window, days: on ? draft.send_window.days.filter((x) => x !== i) : [...draft.send_window.days, i].sort() } })}
                        className={cn("h-9 w-12 rounded-control border", on ? "border-accent bg-accent text-on-accent" : "border-line-strong bg-surface")}>{d}</button>
                    );
                  })}
                </div>
              </fieldset>
              <div className="grid gap-4 sm:grid-cols-3">
                <TextField label="From" type="time" value={draft.send_window.start} onChange={(e) => patch({ send_window: { ...draft.send_window, start: e.target.value } })} />
                <TextField label="Until" type="time" value={draft.send_window.end} onChange={(e) => patch({ send_window: { ...draft.send_window, end: e.target.value } })} />
                <SelectField label="Timezone" value={draft.timezone} options={timezoneOptions} onChange={(e) => patch({ timezone: e.target.value })} />
              </div>
              <TextField label="Cooldown between campaigns (days)" type="number" min={0} max={365} value={draft.cooldown_days}
                hint="Skip people emailed by another campaign within this many days."
                onChange={(e) => patch({ cooldown_days: Math.min(365, Math.max(0, Number(e.target.value) || 0)) })} />
              <CheckboxField label="Track opens" hint="Adds an invisible image. Open rates are only directional and may lower deliverability."
                checked={draft.track_opens} onCheckedChange={(v) => patch({ track_opens: v === true })} />
              <CheckboxField label="Track clicks" hint="Rewrites links through a redirect." checked={draft.track_clicks}
                onCheckedChange={(v) => patch({ track_clicks: v === true })} />
            </div>
          </Panel>
        )}
        <FormError message={save.error ? errorMessage(save.error) : undefined} />
        <div className="flex flex-wrap items-center gap-3">
          {stage > 0 && <Button onClick={() => setStage(stage - 1)}>Back</Button>}
          <Button type="submit" variant="primary" permission="campaigns.write" loading={save.isPending} disabledReason={problem ?? undefined}>
            {stage === STAGES.length - 1 ? "Save and review" : "Save and continue"}
          </Button>
          {problem && <span className="text-[13px] text-muted">{problem}</span>}
        </div>
      </form>
    </>
  );
}
