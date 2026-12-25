import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { useCan, useWorkspace } from "@/auth/workspace";
import { Button, Dialog, FormError, SelectField, TextareaField, TextField, toast } from "@/components/ui";
import { api, isApiError, wsPath } from "@/lib/api";
import { applyNestedError } from "../prospecting/utils";

export const columnSchema = z.object({
  name: z.string().trim().min(1, "Name the column.").max(80),
  kind: z.enum(["formula", "ai", "http", "lookup"]),
  expression: z.string().max(500),
  prompt: z.string().max(1000),
  url: z.string().max(500),
  json_path: z.string().max(200),
  entity: z.enum(["company", "contact"]),
  field: z.string(),
}).superRefine((v, ctx) => {
  const need = (ok: boolean, path: "expression" | "prompt" | "url" | "field", message: string) => {
    if (!ok) ctx.addIssue({ code: "custom", path: [path], message });
  };
  if (v.kind === "formula") need(Boolean(v.expression.trim()), "expression", "Write a formula.");
  if (v.kind === "ai") need(Boolean(v.prompt.trim()), "prompt", "Write an instruction.");
  if (v.kind === "http") need(/^https?:\/\/.+/i.test(v.url), "url", "Give a public http or https address.");
  if (v.kind === "lookup") need(Boolean(v.field), "field", "Choose a field.");
});
type Values = z.infer<typeof columnSchema>;

const LOOKUP = {
  company: ["name", "website_url", "industry", "employee_count", "geography", "revenue_band", "description", "tech_stack", "funding_stage"],
  contact: ["first_name", "last_name", "job_title", "seniority", "email", "phone", "linkedin_url", "lawful_basis", "consent_source", "email_status"],
};

export function ColumnDialog({ fields, onCreated }: { fields: string[]; onCreated: () => unknown }) {
  const ws = useWorkspace();
  const isAdmin = useCan("providers.manage");
  const [open, setOpen] = useState(false);
  const form = useForm<Values>({
    resolver: zodResolver(columnSchema),
    defaultValues: { name: "", kind: "formula", expression: "", prompt: "", url: "", json_path: "", entity: "company", field: "" },
  });
  const { errors, isSubmitting } = form.formState;
  const [kind, entity] = useWatch({ control: form.control, name: ["kind", "entity"] });
  return (
    <Dialog open={open} title="Add a column" onOpenChange={(v) => {
      setOpen(v);
      form.reset();
    }} trigger={<Button permission="enrichment.run">Add column</Button>}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (v) => {
        const config = v.kind === "formula" ? { expression: v.expression } : v.kind === "ai" ? { prompt: v.prompt }
          : v.kind === "http" ? { url: v.url, json_path: v.json_path } : { entity: v.entity, field: v.field };
        try {
          await api.post(wsPath(ws.id, "enrichment/columns"), { name: v.name, kind: v.kind, config });
          toast.success("Column added", v.name);
          setOpen(false);
          form.reset();
          await onCreated();
        } catch (e) {
          // The formula engine reports its own field name.
          if (isApiError(e) && e.fields.expression) form.setError("expression", { message: e.fields.expression.join(" ") });
          else applyNestedError(form, e);
        }
      })}>
        <FormError message={errors.root?.message} />
        <TextField label="Column name" error={errors.name?.message} {...form.register("name")} />
        <SelectField label="Type" {...form.register("kind")} options={[
          { value: "formula", label: "Formula" }, { value: "ai", label: "AI instruction" },
          { value: "lookup", label: "Lookup a field" },
          { value: "http", label: isAdmin ? "HTTP request" : "HTTP request (admins only)", disabled: !isAdmin },
        ]} />
        {kind === "formula" && <TextareaField label="Formula" rows={2} error={errors.expression?.message} {...form.register("expression")}
          hint={`For example: concat(first_name, " at ", company_name). Fields: ${fields.join(", ")}`} />}
        {kind === "ai" && <TextareaField label="Instruction" error={errors.prompt?.message} {...form.register("prompt")}
          hint="Field names in braces are replaced, for example {company_name}. Email and phone are never sent to the model." />}
        {kind === "http" && <>
          <TextField label="Address" error={errors.url?.message} {...form.register("url")} hint="Fixed host; fields like {company_domain} may appear in the path or query. Lead values are sent to that server." />
          <TextField label="Response path (optional)" placeholder="data.0.name" {...form.register("json_path")} />
        </>}
        {kind === "lookup" && <>
          <SelectField label="Record" options={[{ value: "company", label: "Company" }, { value: "contact", label: "Contact" }]} {...form.register("entity")} />
          <SelectField label="Field" error={errors.field?.message} {...form.register("field")}
            options={[{ value: "", label: "Choose" }, ...LOOKUP[entity].map((f) => ({ value: f, label: f.replace(/_/g, " ") }))]} />
        </>}
        <Button type="submit" variant="primary" loading={isSubmitting}>Add column</Button>
      </form>
    </Dialog>
  );
}
