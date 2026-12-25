import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useEffect, type ReactNode } from "react";
import { Controller, useForm, type DefaultValues, type FieldValues, type UseFormReturn } from "react-hook-form";
import { z } from "zod";

import { useCan, useWorkspace, workspaceKey, type Workspace } from "@/auth/workspace";
import {
  Button, Checkbox, ConfirmDialog, FormError, PageHeader, Panel, SelectField, Tabs, TextareaField, TextField, toast,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { timezoneOptions, WORKSPACE_TYPES } from "../onboarding/timezones";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

/** One PATCH form per subject, so saving one never sends half-edited values from another. */
function useSettingsForm<T extends FieldValues>(schema: z.ZodType<T, T>, values: (ws: Workspace) => T) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const form = useForm<T>({ resolver: zodResolver(schema), defaultValues: values(ws) as DefaultValues<T> });
  const save = useMutation({
    mutationFn: (v: T) => api.patch<Workspace>(wsPath(ws.id), v),
    onSuccess: (next) => {
      qc.setQueryData(workspaceKey(ws.id), next);
      void qc.invalidateQueries({ queryKey: ["me"] });
      form.reset(values(next));
      toast.success("Settings saved");
    },
    onError: (e) => applyApiError(form, e),
  });
  const dirty = form.formState.isDirty;
  useEffect(() => {
    if (!dirty) return;
    const warn = (e: BeforeUnloadEvent) => e.preventDefault();
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [dirty]);
  return { form, save };
}

function SettingsForm<T extends FieldValues>({ form, save, children }: {
  form: UseFormReturn<T>;
  save: { mutate: (v: T) => void; isPending: boolean };
  children: ReactNode;
}) {
  const editable = useCan("workspace.configure");
  return (
    <form noValidate className="max-w-2xl" onSubmit={form.handleSubmit((v) => save.mutate(v as T))}>
      <Panel>
        <fieldset disabled={!editable} className="flex min-w-0 flex-col gap-4">
          <FormError message={form.formState.errors.root?.message as string | undefined} />
          {children}
        </fieldset>
        <div className="mt-5 flex flex-wrap items-center gap-3 border-t border-line pt-4">
          <Button type="submit" variant="primary" permission="workspace.configure" loading={save.isPending}
            disabled={!form.formState.isDirty}>Save changes</Button>
          {!editable && <p className="text-muted">You can view these settings. Owners and admins can change them.</p>}
        </div>
      </Panel>
    </form>
  );
}

const profileSchema = z.object({
  name: z.string().trim().min(1, "Enter a name.").max(120),
  workspace_type: z.enum(["sales_team", "agency_client", "individual"]),
  company_website: z.union([z.literal(""), z.url("Enter a full address, starting with https://")]),
  timezone: z.string().min(1),
});

function Profile() {
  const { form, save } = useSettingsForm(profileSchema, (ws) => ({
    name: ws.name, workspace_type: ws.workspace_type, company_website: ws.company_website, timezone: ws.timezone,
  }));
  const e = form.formState.errors;
  return (
    <SettingsForm form={form} save={save}>
      <TextField label="Workspace name" error={e.name?.message} {...form.register("name")} />
      <SelectField label="Workspace type" options={WORKSPACE_TYPES} {...form.register("workspace_type")} />
      <TextField label="Company website" type="url" error={e.company_website?.message} {...form.register("company_website")} />
      <SelectField label="Timezone" options={timezoneOptions} error={e.timezone?.message} {...form.register("timezone")} />
    </SettingsForm>
  );
}

const sendingSchema = z.object({
  default_send_window: z.object({
    days: z.array(z.number()).min(1, "Choose at least one day."),
    start: z.string().min(1, "Enter a start time."),
    end: z.string().min(1, "Enter an end time."),
  }).refine((w) => w.start < w.end, { path: ["end"], message: "The end must be after the start." }),
  sender_identity: z.string().max(200),
  postal_address: z.string().max(300),
});

function Sending() {
  const { form, save } = useSettingsForm(sendingSchema, (ws) => ({
    default_send_window: {
      days: ws.default_send_window?.days ?? [0, 1, 2, 3, 4],
      start: ws.default_send_window?.start ?? "09:00",
      end: ws.default_send_window?.end ?? "17:00",
    },
    sender_identity: ws.sender_identity ?? "",
    postal_address: ws.postal_address ?? "",
  }));
  const ws = useWorkspace();
  const e = form.formState.errors;
  return (
    <SettingsForm form={form} save={save}>
      <Controller control={form.control} name="default_send_window.days" render={({ field, fieldState }) => (
        <fieldset>
          <legend className="font-medium">Sending days</legend>
          <div className="mt-2 flex flex-wrap gap-x-4 gap-y-2">
            {DAYS.map((d, i) => (
              <span key={d} className="flex items-center gap-1.5">
                <Checkbox id={`day-${i}`} checked={field.value.includes(i)}
                  onCheckedChange={(v) => field.onChange(v === true ? [...field.value, i].sort() : field.value.filter((x) => x !== i))} />
                <label htmlFor={`day-${i}`}>{d}</label>
              </span>
            ))}
          </div>
          {fieldState.error && <p role="alert" className="mt-1.5 text-[13px] text-danger">{fieldState.error.message}</p>}
        </fieldset>
      )} />
      <div className="grid grid-cols-2 gap-3">
        <TextField label="From" type="time" error={e.default_send_window?.start?.message} {...form.register("default_send_window.start")} />
        <TextField label="Until" type="time" error={e.default_send_window?.end?.message} {...form.register("default_send_window.end")} />
      </div>
      <p className="-mt-2 text-[13px] text-muted">Times are in {ws.timezone}.</p>
      <TextField label="Sender identity" hint="The person or company named as the sender." error={e.sender_identity?.message} {...form.register("sender_identity")} />
      <TextareaField label="Postal address" hint="Shown in the footer of campaign emails, as anti-spam law requires." rows={3}
        error={e.postal_address?.message} {...form.register("postal_address")} />
    </SettingsForm>
  );
}

const whole = (min: number, max: number) =>
  z.number({ error: "Enter a number." }).int("Enter a whole number.").min(min, `At least ${min}.`).max(max, `At most ${max}.`);
const securitySchema = z.object({ retention_days: whole(30, 3650), session_idle_minutes: whole(5, 1440) });

function DataAndSessions() {
  const { form, save } = useSettingsForm(securitySchema, (ws) => ({
    retention_days: ws.retention_days, session_idle_minutes: ws.session_idle_minutes,
  }));
  const e = form.formState.errors;
  return (
    <SettingsForm form={form} save={save}>
      <TextField label="Keep prospect data for (days)" type="number" hint="30 to 3650. Older data is removed automatically."
        error={e.retention_days?.message} {...form.register("retention_days", { valueAsNumber: true })} />
      <TextField label="Sign out after inactivity (minutes)" type="number" hint="5 to 1440."
        error={e.session_idle_minutes?.message} {...form.register("session_idle_minutes", { valueAsNumber: true })} />
    </SettingsForm>
  );
}

function DeleteWorkspace() {
  const ws = useWorkspace();
  return (
    <Panel className="max-w-2xl" title="Delete this workspace">
      <p className="mb-4 max-w-prose">
        Everyone loses access to {ws.name} and its campaigns stop. You cannot undo this from the app.
      </p>
      <ConfirmDialog danger title={`Delete ${ws.name}?`} confirmLabel="Delete workspace" typeToConfirm={ws.name}
        consequence={<p>All members lose access immediately.</p>}
        trigger={<Button variant="danger" permission="workspace.delete">Delete workspace</Button>}
        onConfirm={async () => {
          await api.delete(wsPath(ws.id), { confirm_name: ws.name });
          window.location.assign("/app");
        }} />
    </Panel>
  );
}

function ExportData() {
  const ws = useWorkspace();
  const run = useMutation({
    mutationFn: () => api.download(wsPath(ws.id, "export"), `workspace-export-${new Date().toISOString().slice(0, 10)}.zip`),
    onError: (e) => toast.error("Export failed", errorMessage(e)),
  });
  return (
    <Panel className="max-w-2xl" title="Export workspace data">
      <p className="mb-4 max-w-prose">
        A ZIP of JSON files with this workspace&rsquo;s companies, contacts, leads, campaigns, messages, deals, notes and history.
        It never includes passwords, API keys, tokens or mailbox and provider credentials. It contains personal data, so keep it safe.
      </p>
      <Button permission="workspace.export" loading={run.isPending} onClick={() => run.mutate()}>Download export</Button>
    </Panel>
  );
}

export default function WorkspaceSettings() {
  return (
    <>
      <PageHeader title="Workspace settings" />
      <Tabs label="Settings sections" tabs={[
        { value: "profile", label: "Profile", content: <Profile /> },
        { value: "sending", label: "Sending", content: <Sending /> },
        { value: "data", label: "Data and sessions", content: <DataAndSessions /> },
        { value: "export", label: "Export", content: <ExportData /> },
        { value: "delete", label: "Delete", content: <DeleteWorkspace /> },
      ]} />
    </>
  );
}
