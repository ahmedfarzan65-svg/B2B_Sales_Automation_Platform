import { keepPreviousData, useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Sparkles } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate, useParams } from "react-router";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, Dialog, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, isApiError, wsPath } from "@/lib/api";
import { humanize } from "@/lib/format";
import { ContactPicker, type PickContact } from "./ContactPicker";
import { MessageFields } from "./MessageFields";
import type { Preview, Template } from "./mergeFields";
import { SpamMeter } from "./SpamMeter";
import { variantLabel } from "./TemplateList";

interface Draft {
  name: string;
  subject: string;
  body: string;
  variant: Template["variant"];
  claims: Template["claims"];
}
const BLANK: Draft = { name: "", subject: "", body: "", variant: "manual", claims: [] };

export default function TemplateEditor() {
  const ws = useWorkspace();
  const { templateId } = useParams();
  const query = useQuery({
    queryKey: ["ws", ws.id, "templates", templateId],
    queryFn: ({ signal }) => api.get<Template>(wsPath(ws.id, `templates/${templateId}`), undefined, signal),
    enabled: Boolean(templateId),
  });
  if (templateId && query.isPending) return <LoadingBlock label="Loading template" />;
  if (query.error) return <ErrorState error={query.error} onRetry={() => void query.refetch()} />;
  return <Editor key={templateId ?? "new"} existing={query.data} />;
}

function useDebounced<T>(value: T, ms = 450) {
  const [v, setV] = useState(value);
  useEffect(() => {
    const t = setTimeout(() => setV(value), ms);
    return () => clearTimeout(t);
  }, [value, ms]);
  return v;
}

function Editor({ existing }: { existing?: Template }) {
  const ws = useWorkspace();
  const canWrite = useCan("campaigns.write");
  const navigate = useNavigate();
  const qc = useQueryClient();
  const [draft, setDraft] = useState<Draft>(existing ?? BLANK);
  const [contact, setContact] = useState<PickContact | null>(null);
  const patch = (p: Partial<Draft>) => setDraft((d) => ({ ...d, ...p }));

  const previewInput = useDebounced(JSON.stringify([draft.subject, draft.body, contact?.id]));
  const [subject, body, contactId] = JSON.parse(previewInput) as [string, string, string | null];
  const preview = useQuery({
    queryKey: ["ws", ws.id, "template-preview", previewInput],
    queryFn: () => api.post<Preview>(wsPath(ws.id, "templates/preview"),
      { subject, body, ...(contactId ? { contact_id: contactId } : {}) }),
    enabled: body.trim().length > 0,
    placeholderData: keepPreviousData,
  });

  const save = useMutation({
    mutationFn: () => {
      const data = { name: draft.name.trim(), subject: draft.subject, body: draft.body, variant: draft.variant, claims: draft.claims };
      return existing
        ? api.patch<Template>(wsPath(ws.id, `templates/${existing.id}`), data)
        : api.post<Template>(wsPath(ws.id, "templates"), data);
    },
    onSuccess: async (t) => {
      toast.success("Template saved");
      await qc.invalidateQueries({ queryKey: ["ws", ws.id, "templates"] });
      if (!existing) void navigate(`/app/w/${ws.id}/templates/${t.id}`, { replace: true });
    },
  });
  const fieldErrors = isApiError(save.error) ? save.error.fields : {};

  function submit(e: FormEvent) {
    e.preventDefault();
    save.mutate();
  }

  return (
    <>
      <PageHeader title={existing ? existing.name : "New template"} back={{ to: `/app/w/${ws.id}/templates`, label: "Templates" }}
        actions={<Copywriter onUse={(d) => patch(d)} />} />
      <div className="grid gap-6 lg:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <Panel title="Message" actions={<Badge>{variantLabel[draft.variant]}</Badge>}>
          <form noValidate className="flex flex-col gap-4" onSubmit={submit}>
            <FormError message={save.error && !fieldErrors.name && !fieldErrors.body ? errorMessage(save.error) : undefined} />
            <TextField label="Template name" value={draft.name} maxLength={140} disabled={!canWrite}
              error={fieldErrors.name?.join(" ")} onChange={(e) => patch({ name: e.target.value })} />
            <MessageFields subject={draft.subject} body={draft.body} disabled={!canWrite}
              onChange={(p) => patch(p)} />
            <FormError message={fieldErrors.body?.join(" ")} />
            <div>
              <Button type="submit" variant="primary" permission="campaigns.write" loading={save.isPending}
                disabledReason={!draft.name.trim() || !draft.body.trim() ? "Add a name and a message first." : undefined}>
                Save template
              </Button>
            </div>
          </form>
        </Panel>
        <div className="flex min-w-0 flex-col gap-6">
          <Panel title="Preview" description="Exactly what a recipient would see.">
            <div className="flex flex-col gap-4">
              <ContactPicker value={contact} onChange={setContact} label="Preview as" />
              {preview.error ? <FormError message={errorMessage(preview.error)} /> : null}
              {!draft.body.trim() ? <p className="text-muted">Write a message to see the preview.</p> : preview.data ? (
                <>
                  <article aria-label="Message preview" className="rounded-control border border-line bg-paper p-4">
                    <p className="border-b border-line pb-2 font-medium">{preview.data.subject || "(no subject)"}</p>
                    <p className="mt-3 whitespace-pre-wrap break-words">{preview.data.body}</p>
                  </article>
                  {preview.data.unfilled.length > 0 && (
                    <p role="status" className="text-warning">
                      Missing for this contact: {preview.data.unfilled.map(humanize).join(", ")}. A send would be blocked.
                    </p>
                  )}
                  <SpamMeter score={preview.data.spam_score} reasons={preview.data.spam_reasons} />
                </>
              ) : <LoadingBlock rows={3} label="Rendering preview" />}
            </div>
          </Panel>
          {draft.variant !== "manual" && (
            <Panel title="Where the claims come from" description="Each factual sentence is tied to a field on the record.">
              {draft.claims.length === 0 ? <p className="text-muted">This draft makes no claims about the recipient.</p> : (
                <ul className="flex flex-col divide-y divide-line">
                  {draft.claims.map((c, i) => (
                    <li key={i} className="py-2">
                      <p>“{c.claim}”</p>
                      <p className="text-[13px] text-muted">{humanize(c.field)}: {c.value}</p>
                    </li>
                  ))}
                </ul>
              )}
            </Panel>
          )}
        </div>
      </div>
    </>
  );
}

interface CopyResult {
  template_subject: string;
  template_body: string;
  variant: Template["variant"];
  claims: Template["claims"];
  provider: string;
}

function Copywriter({ onUse }: { onUse: (d: Partial<Draft>) => void }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const [contact, setContact] = useState<PickContact | null>(null);
  const [goal, setGoal] = useState("");
  const [offer, setOffer] = useState("");
  const [variant, setVariant] = useState("grounded");
  const draft = useMutation({
    mutationFn: () => api.post<CopyResult>(wsPath(ws.id, "copywriter/draft"), { contact_id: contact!.id, goal, offer, variant }),
  });
  const result = draft.data;
  return (
    <Dialog open={open} onOpenChange={(v) => { setOpen(v); if (!v) draft.reset(); }} title="Draft with AI"
      description="A draft you review before saving. Nothing is sent."
      trigger={<Button permission="campaigns.write"><Sparkles />Draft with AI</Button>}>
      <form className="flex flex-col gap-4" onSubmit={(e) => { e.preventDefault(); draft.mutate(); }}>
        <ContactPicker value={contact} onChange={setContact} label="Write for" />
        <TextField label="Goal" hint="For example: a 20 minute call about onboarding" value={goal} maxLength={200} onChange={(e) => setGoal(e.target.value)} />
        <TextareaField label="Your offer (optional)" rows={3} maxLength={600} value={offer} onChange={(e) => setOffer(e.target.value)} />
        <SelectField label="Method" value={variant} onChange={(e) => setVariant(e.target.value)}
          options={[{ value: "grounded", label: "Grounded in the record (recommended)" }, { value: "ungrounded", label: "Ungrounded (no record facts)" }]} />
        <FormError message={draft.error ? errorMessage(draft.error) : undefined} />
        <Button type="submit" loading={draft.isPending} disabledReason={!contact || !goal.trim() ? "Choose a contact and describe the goal." : undefined}>
          Write draft
        </Button>
        {result && (
          <section aria-label="Draft" className="flex flex-col gap-3 border-t border-line pt-4">
            {result.provider === "local" && <p className="text-[13px] text-muted">Written by the built-in rules. No external AI provider is configured.</p>}
            <p className="font-medium">{result.template_subject}</p>
            <p className="whitespace-pre-wrap rounded-control border border-line bg-paper p-3">{result.template_body}</p>
            <p className="text-[13px] text-muted">{result.claims.length} verified claims. Contact facts were turned back into merge fields.</p>
            <Button variant="primary" onClick={() => {
              onUse({ subject: result.template_subject, body: result.template_body, variant: result.variant, claims: result.claims });
              setOpen(false);
              draft.reset();
            }}>Use this draft</Button>
          </section>
        )}
      </form>
    </Dialog>
  );
}
