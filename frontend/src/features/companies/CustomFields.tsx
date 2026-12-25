import { zodResolver } from "@hookform/resolvers/zod";
import { useQueryClient } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import {
  Button, ConfirmDialog, ErrorState, FormError, LoadingBlock, PageHeader, Panel, SelectField, TextField, toast,
} from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { humanize } from "@/lib/format";
import { useCustomFields } from "../prospecting/utils";

const schema = z.object({
  entity_type: z.enum(["company", "contact"]),
  label: z.string().trim().min(1, "Name the field.").max(80),
  key: z.string().regex(/^[a-z][a-z0-9_]{0,39}$/, "Lowercase letters, digits and underscores, starting with a letter."),
  field_type: z.enum(["text", "number", "date", "bool"]),
});
type Values = z.infer<typeof schema>;
const TYPES = { text: "Text", number: "Number", date: "Date", bool: "Yes or no" };

export default function CustomFields() {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const query = useCustomFields();
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { entity_type: "company", label: "", key: "", field_type: "text" } });
  const { errors, isSubmitting } = form.formState;
  const refresh = () => qc.invalidateQueries({ queryKey: ["ws", ws.id, "custom-fields"] });
  const label = form.register("label");
  return (
    <>
      <PageHeader title="Custom fields" description="Extra details to keep on companies and contacts. Up to 50 of each." />
      <div className="flex max-w-3xl flex-col gap-6">
        <Panel title="Fields" flush>
          {query.isPending ? <div className="p-5"><LoadingBlock /></div>
            : query.error ? <ErrorState error={query.error} onRetry={() => void query.refetch()} />
              : query.data.length === 0 ? <p className="p-5 text-muted">No custom fields yet. Add the first one below.</p>
                : (
                  <ul>
                    {query.data.map((f) => (
                      <li key={f.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-5 py-3 last:border-0">
                        <span className="min-w-0 flex-1 basis-40 font-medium">{f.label} <span className="font-normal text-muted">{f.key}</span></span>
                        <span className="text-muted">{humanize(f.entity_type)} · {TYPES[f.field_type]}</span>
                        <ConfirmDialog danger title={`Delete ${f.label}?`} confirmLabel="Delete field"
                          consequence={<p>The field is removed from forms and exports.</p>}
                          trigger={<Button size="sm" variant="ghost" permission="workspace.configure">Delete</Button>}
                          onConfirm={async () => {
                            await api.delete(wsPath(ws.id, `custom-fields/${f.id}`));
                            toast.success("Field deleted");
                            await refresh();
                          }} />
                      </li>
                    ))}
                  </ul>
                )}
        </Panel>
        <Panel title="Add a field">
          <form noValidate className="grid gap-4 sm:grid-cols-2" onSubmit={form.handleSubmit(async (v) => {
            try {
              await api.post(wsPath(ws.id, "custom-fields"), v);
              toast.success("Field added", v.label);
              form.reset({ ...form.getValues(), label: "", key: "" });
              await refresh();
            } catch (e) {
              applyApiError(form, e);
            }
          })}>
            <div className="sm:col-span-2"><FormError message={errors.root?.message} /></div>
            <SelectField label="Applies to" options={[{ value: "company", label: "Companies" }, { value: "contact", label: "Contacts" }]} {...form.register("entity_type")} />
            <SelectField label="Type" options={Object.entries(TYPES).map(([value, l]) => ({ value, label: l }))} {...form.register("field_type")} />
            <TextField label="Label" error={errors.label?.message} {...label} onChange={(e) => {
              void label.onChange(e);
              if (!form.formState.dirtyFields.key) {
                form.setValue("key", e.target.value.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^[^a-z]+|_+$/g, "").slice(0, 40));
              }
            }} />
            <TextField label="Key" hint="Used in exports and formulas." error={errors.key?.message} {...form.register("key")} />
            <div><Button type="submit" variant="primary" permission="workspace.configure" loading={isSubmitting}>Add field</Button></div>
          </form>
        </Panel>
      </div>
    </>
  );
}
