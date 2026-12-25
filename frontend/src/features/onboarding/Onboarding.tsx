import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link, useNavigate } from "react-router";
import { z } from "zod";

import { Brand } from "@/app/Brand";
import { workspaceHref } from "@/app/paths";
import { meKey, useSignOut, useUser } from "@/auth/session";
import type { Workspace } from "@/auth/workspace";
import { Button, FormError, SelectField, TextField } from "@/components/ui";
import { api } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { localTimezone, timezoneOptions, WORKSPACE_TYPES } from "./timezones";

const schema = z.object({
  name: z.string().trim().min(1, "Name your workspace.").max(120),
  workspace_type: z.enum(["sales_team", "agency_client", "individual"]),
  company_website: z.union([z.literal(""), z.url("Enter a full address, starting with https://")]),
  timezone: z.string().min(1),
});
type Values = z.infer<typeof schema>;

export default function Onboarding() {
  const me = useUser();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const signOut = useSignOut();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { name: "", workspace_type: "sales_team", company_website: "", timezone: localTimezone() },
  });
  const errors = form.formState.errors;
  const create = useMutation({
    mutationFn: (v: Values) => api.post<Workspace>("/workspaces", v),
    onSuccess: async (ws) => {
      await qc.invalidateQueries({ queryKey: meKey });
      void navigate(workspaceHref(ws.id));
    },
    onError: (e) => applyApiError(form, e),
  });
  const first = me.workspaces.length === 0;

  return (
    <div className="min-h-screen">
      <header className="on-navy flex items-center justify-between gap-3 bg-navy px-5 py-3 text-white">
        <Brand />
        <Button variant="ghost" className="text-white hover:bg-navy-raised" onClick={() => signOut.mutate()}>Sign out</Button>
      </header>
      <main className="mx-auto max-w-lg px-5 py-10">
        <h1 className="text-[28px]">{first ? "Create your first workspace" : "Create a workspace"}</h1>
        <p className="mt-2 text-muted">
          A workspace holds one team's leads, campaigns and settings, kept apart from every other. You will be its owner.
        </p>
        <form noValidate className="mt-6 flex flex-col gap-4 rounded-panel border border-line bg-surface p-5"
          onSubmit={form.handleSubmit((v) => create.mutate(v))}>
          <FormError message={errors.root?.message} />
          <TextField label="Company or workspace name" error={errors.name?.message} {...form.register("name")} />
          <SelectField label="How will you use it?" options={WORKSPACE_TYPES} {...form.register("workspace_type")} />
          <TextField label="Company website (optional)" type="url" placeholder="https://example.com" error={errors.company_website?.message} {...form.register("company_website")} />
          <SelectField label="Timezone" hint="Used for sending windows." options={timezoneOptions} error={errors.timezone?.message} {...form.register("timezone")} />
          <Button type="submit" variant="primary" size="lg" loading={create.isPending}>Create workspace</Button>
          {!first && <Button asChild variant="ghost"><Link to="/app">Cancel</Link></Button>}
        </form>
        {first && <p className="mt-4 text-[13px] text-muted">Expecting an invitation instead? Open the link in the invitation email.</p>}
      </main>
    </div>
  );
}
