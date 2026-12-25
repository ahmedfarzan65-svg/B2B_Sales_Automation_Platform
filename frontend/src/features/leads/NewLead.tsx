import { zodResolver } from "@hookform/resolvers/zod";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import { Button, Dialog, FormError, TextField, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { applyNestedError } from "../prospecting/utils";

export const newLeadSchema = z.object({
  first_name: z.string().max(80),
  last_name: z.string().max(80),
  email: z.union([z.literal(""), z.email("Enter a valid email address.")]),
  company_name: z.string().max(200),
  domain: z.string().max(253),
}).refine((v) => v.first_name || v.last_name || v.email || v.company_name || v.domain,
  { path: ["email"], message: "Give a person or a company." });
type Values = z.infer<typeof newLeadSchema>;

export function NewLead({ onCreated }: { onCreated: (id: string) => unknown }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const form = useForm<Values>({ resolver: zodResolver(newLeadSchema), defaultValues: { first_name: "", last_name: "", email: "", company_name: "", domain: "" } });
  const { errors, isSubmitting } = form.formState;
  return (
    <Dialog open={open} title="Add a lead" onOpenChange={(v) => {
      setOpen(v);
      form.reset();
    }} trigger={<Button variant="primary" permission="leads.write">Add lead</Button>}>
      <form noValidate className="grid gap-4 sm:grid-cols-2" onSubmit={form.handleSubmit(async (v) => {
        const { company_name, domain, ...person } = v;
        const hasPerson = person.first_name || person.last_name || person.email;
        try {
          const lead = await api.post<{ id: string }>(wsPath(ws.id, "leads"), {
            ...(hasPerson ? { contact: person } : {}),
            ...(company_name || domain ? { company: { name: company_name, domain } } : {}),
          });
          toast.success("Lead saved");
          setOpen(false);
          await onCreated(lead.id);
        } catch (e) {
          applyNestedError(form, e);
        }
      })}>
        <div className="sm:col-span-2"><FormError message={errors.root?.message} /></div>
        <TextField label="First name" error={errors.first_name?.message} {...form.register("first_name")} />
        <TextField label="Last name" error={errors.last_name?.message} {...form.register("last_name")} />
        <TextField label="Email" type="email" className="sm:col-span-2" error={errors.email?.message} {...form.register("email")} />
        <TextField label="Company" error={errors.company_name?.message} {...form.register("company_name")} />
        <TextField label="Company domain" error={errors.domain?.message} {...form.register("domain")} />
        <div className="sm:col-span-2"><Button type="submit" variant="primary" loading={isSubmitting}>Save lead</Button></div>
      </form>
    </Dialog>
  );
}
