import { zodResolver } from "@hookform/resolvers/zod";
import { useState, type ReactElement } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import { Button, Drawer, FormError, TextareaField, TextField, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { CustomInputs } from "../prospecting/CustomInputs";
import { customPayload, customValues } from "../prospecting/customValues";
import type { Company } from "../prospecting/types";
import { applyNestedError, useCustomFields } from "../prospecting/utils";

const schema = z.object({
  name: z.string().trim().max(200),
  domain: z.string().trim().max(253),
  industry: z.string().max(100),
  employee_count: z.string().regex(/^\d*$/, "Enter a whole number."),
  revenue_band: z.string().max(40),
  geography: z.string().max(100),
  description: z.string().max(5000),
}).refine((v) => v.name || v.domain, { path: ["name"], message: "Give a name or a domain." });
type Values = z.infer<typeof schema>;

export function CompanyForm({ company, trigger, onSaved }: {
  company?: Company;
  trigger: ReactElement;
  onSaved: (saved: Company) => unknown;
}) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const fields = useCustomFields("company").data ?? [];
  const before = customValues(company?.attributes ?? {});
  const [custom, setCustom] = useState(before);
  const defaults: Values = {
    name: company?.name ?? "", domain: company?.domain ?? "", industry: company?.industry ?? "",
    employee_count: company?.employee_count?.toString() ?? "", revenue_band: company?.revenue_band ?? "",
    geography: company?.geography ?? "", description: company?.description ?? "",
  };
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: defaults });
  const { errors, isSubmitting } = form.formState;
  return (
    <Drawer open={open} trigger={trigger} title={company ? "Edit company" : "Add company"} onOpenChange={(v) => {
      setOpen(v);
      if (v) {
        form.reset(defaults);
        setCustom(before);
      }
    }}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (v) => {
        const body = {
          ...v,
          name: v.name || undefined,
          employee_count: v.employee_count ? Number(v.employee_count) : null,
          custom: customPayload(fields, custom, before),
        };
        try {
          const saved = company
            ? await api.patch<Company>(wsPath(ws.id, `companies/${company.id}`), body)
            : await api.post<Company>(wsPath(ws.id, "companies"), body);
          toast.success(company ? "Company saved" : "Company added", saved.name);
          setOpen(false);
          await onSaved(saved);
        } catch (e) {
          applyNestedError(form, e);
        }
      })}>
        <FormError message={errors.root?.message} />
        <TextField label="Name" error={errors.name?.message} {...form.register("name")} />
        <TextField label="Domain" placeholder="example.com" error={errors.domain?.message} {...form.register("domain")} />
        <TextField label="Industry" error={errors.industry?.message} {...form.register("industry")} />
        <TextField label="Employees" inputMode="numeric" error={errors.employee_count?.message} {...form.register("employee_count")} />
        <TextField label="Revenue band" error={errors.revenue_band?.message} {...form.register("revenue_band")} />
        <TextField label="Location" error={errors.geography?.message} {...form.register("geography")} />
        <TextareaField label="Description" error={errors.description?.message} {...form.register("description")} />
        <CustomInputs fields={fields} values={custom} onChange={setCustom} />
        <Button type="submit" variant="primary" permission="leads.write" loading={isSubmitting}>Save company</Button>
      </form>
    </Drawer>
  );
}
