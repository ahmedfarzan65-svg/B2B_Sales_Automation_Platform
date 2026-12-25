import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, TextField, toast,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatDate, formatMoney, humanize } from "@/lib/format";
import { applyNestedError } from "../prospecting/utils";

const PROVIDERS = [
  { value: "apollo", label: "Apollo" }, { value: "hunter", label: "Hunter" }, { value: "pdl", label: "People Data Labs" },
  { value: "anthropic", label: "Anthropic" }, { value: "openai", label: "OpenAI" }, { value: "twilio", label: "Twilio" },
];

export const keySchema = z.object({
  provider: z.enum(["apollo", "hunter", "pdl", "anthropic", "openai", "twilio"]),
  secret: z.string().trim().min(8, "Keys are at least 8 characters.").max(500).regex(/^\S+$/, "A key has no spaces."),
  label: z.string().max(80),
  account_sid: z.string().max(100),
  from_number: z.string().max(100),
  messaging_service_sid: z.string().max(100),
});
type Values = z.infer<typeof keySchema>;

interface Credential {
  id: string;
  provider: string;
  label: string;
  masked: string;
  status: string;
  created_at: string;
}

export default function ProviderKeys() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const canManage = useCan("providers.manage");
  const key = ["ws", ws.id, "provider-credentials"];
  const saved = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<Credential[]>(wsPath(ws.id, "provider-credentials"), undefined, signal),
  });
  const catalogue = useQuery({
    queryKey: ["ws", ws.id, "enrichment", "providers"],
    queryFn: ({ signal }) => api.get<{ providers: { provider: string; sandbox: boolean; unit_cost: number; fields: string[] }[] }>(
      wsPath(ws.id, "enrichment/providers"), undefined, signal),
  });
  const form = useForm<Values>({
    resolver: zodResolver(keySchema),
    defaultValues: { provider: "apollo", secret: "", label: "", account_sid: "", from_number: "", messaging_service_sid: "" },
  });
  const { errors, isSubmitting } = form.formState;
  const provider = useWatch({ control: form.control, name: "provider" });
  const refresh = () => Promise.all([qc.invalidateQueries({ queryKey: key }), qc.invalidateQueries({ queryKey: ["ws", ws.id, "enrichment"] }),
    qc.invalidateQueries({ queryKey: ["ws", ws.id, "ai-config"] })]);
  return (
    <>
      <PageHeader title="Data providers" description="Keys are encrypted and can never be read back. Without a key, a provider runs in sandbox mode with made-up, labelled data." />
      <div className="flex max-w-3xl flex-col gap-6">
        <Panel title="Lookup sources" flush>
          {catalogue.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
            : catalogue.error ? <ErrorState error={catalogue.error} onRetry={() => void catalogue.refetch()} />
              : (
                <ul>
                  {catalogue.data.providers.map((p) => (
                    <li key={p.provider} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 last:border-0">
                      <span className="w-24 font-medium">{humanize(p.provider)}</span>
                      {p.sandbox ? <Badge tone="warning">Sandbox</Badge> : <Badge tone="success">Live</Badge>}
                      <span className="tabular text-muted">{p.unit_cost ? `${formatMoney(p.unit_cost)} per lookup` : "Free"}</span>
                      <span className="min-w-0 flex-1 basis-60 text-[13px] text-muted">{p.fields.map(humanize).join(", ")}</span>
                    </li>
                  ))}
                </ul>
              )}
        </Panel>
        <Panel title="Saved keys" flush>
          {saved.isPending ? <div className="p-5"><LoadingBlock rows={3} /></div>
            : saved.error ? <ErrorState error={saved.error} onRetry={() => void saved.refetch()} />
              : saved.data.length === 0 ? <p className="p-5 text-muted">No keys saved. {canManage ? "Add one below to use a live provider." : "Ask an admin to add one."}</p>
                : (
                  <ul>
                    {saved.data.map((c) => (
                      <li key={c.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 last:border-0">
                        <span className="min-w-0 flex-1 basis-40 font-medium">{PROVIDERS.find((p) => p.value === c.provider)?.label ?? c.provider}
                          {c.label && <span className="ml-2 font-normal text-muted">{c.label}</span>}</span>
                        <code className="break-all">{c.masked}</code>
                        <span className="text-muted">Added {formatDate(c.created_at)}</span>
                        <ConfirmDialog danger title="Remove this key?" confirmLabel="Remove key"
                          consequence={<p>The provider goes back to sandbox mode.</p>}
                          trigger={<Button size="sm" variant="ghost" permission="providers.manage">Remove</Button>}
                          onConfirm={async () => {
                            await api.delete(wsPath(ws.id, `provider-credentials/${c.id}`));
                            toast.success("Key removed");
                            await refresh();
                          }} />
                      </li>
                    ))}
                  </ul>
                )}
        </Panel>
        {canManage && (
          <Panel title="Add or replace a key">
            <form noValidate autoComplete="off" className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (v) => {
              const config = v.provider === "twilio" ? Object.fromEntries(
                (["account_sid", "from_number", "messaging_service_sid"] as const).filter((k) => v[k]).map((k) => [k, v[k]])) : {};
              try {
                await api.post(wsPath(ws.id, "provider-credentials"), { provider: v.provider, secret: v.secret, label: v.label, config });
                toast.success("Key saved");
                form.reset();
                await refresh();
              } catch (e) {
                applyNestedError(form, e);
              }
            })}>
              <FormError message={errors.root?.message} />
              <SelectField label="Provider" options={PROVIDERS} {...form.register("provider")} />
              <TextField label={provider === "twilio" ? "Auth token" : "API key"} type="password" autoComplete="new-password" spellCheck={false}
                error={errors.secret?.message} {...form.register("secret")} />
              <TextField label="Label (optional)" error={errors.label?.message} {...form.register("label")} />
              {provider === "twilio" && <>
                <TextField label="Account SID" {...form.register("account_sid")} />
                <TextField label="From number" {...form.register("from_number")} />
                <TextField label="Messaging service SID (optional)" {...form.register("messaging_service_sid")} />
              </>}
              <div><Button type="submit" variant="primary" loading={isSubmitting}>Save key</Button></div>
            </form>
          </Panel>
        )}
      </div>
    </>
  );
}
