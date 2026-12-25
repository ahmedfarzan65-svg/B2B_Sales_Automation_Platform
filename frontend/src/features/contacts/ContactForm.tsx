import { zodResolver } from "@hookform/resolvers/zod";
import { useState, type ReactElement } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import { Button, Drawer, FormError, SelectField, TextField, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { CustomInputs } from "../prospecting/CustomInputs";
import { customPayload, customValues } from "../prospecting/customValues";
import type { Contact } from "../prospecting/types";
import { applyNestedError, useCustomFields } from "../prospecting/utils";

export const contactSchema = z.object({
  first_name: z.string().max(80),
  last_name: z.string().max(80),
  email: z.union([z.literal(""), z.email("Enter a valid email address.")]),
  job_title: z.string().max(120),
  seniority: z.string().max(40),
  phone: z.string().regex(/^$|^[+()\-.\s0-9xext]{3,32}$/, "Enter a valid phone number."),
  linkedin_url: z.string().max(300),
  company_name: z.string().max(200),
  lawful_basis: z.enum(["", "legitimate_interest", "consent", "contract", "legal_obligation"]),
  consent_source: z.string().max(200),
}).refine((v) => v.first_name || v.last_name || v.email, { path: ["email"], message: "Give a name or an email address." });
type Values = z.infer<typeof contactSchema>;

export const LAWFUL_BASES = [
  { value: "", label: "Not recorded" }, { value: "legitimate_interest", label: "Legitimate interest" },
  { value: "consent", label: "Consent" }, { value: "contract", label: "Contract" },
  { value: "legal_obligation", label: "Legal obligation" },
];

export function ContactForm({ contact, trigger, onSaved }: {
  contact?: Contact;
  trigger: ReactElement;
  onSaved: (saved: Contact) => unknown;
}) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const fields = useCustomFields("contact").data ?? [];
  const before = customValues(contact?.attributes ?? {});
  const [custom, setCustom] = useState(before);
  const defaults: Values = {
    first_name: contact?.first_name ?? "", last_name: contact?.last_name ?? "", email: contact?.email ?? "",
    job_title: contact?.job_title ?? "", seniority: contact?.seniority ?? "", phone: contact?.phone ?? "",
    linkedin_url: contact?.linkedin_url ?? "", company_name: "",
    lawful_basis: (contact?.lawful_basis ?? "") as Values["lawful_basis"], consent_source: contact?.consent_source ?? "",
  };
  const form = useForm<Values>({ resolver: zodResolver(contactSchema), defaultValues: defaults });
  const { errors, isSubmitting } = form.formState;
  return (
    <Drawer open={open} trigger={trigger} title={contact ? "Edit contact" : "Add contact"} onOpenChange={(v) => {
      setOpen(v);
      if (v) {
        form.reset(defaults);
        setCustom(before);
      }
    }}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (v) => {
        const { company_name, ...rest } = v;
        const body = { ...rest, custom: customPayload(fields, custom, before), ...(!contact && company_name ? { company_name } : {}) };
        try {
          const saved = contact
            ? await api.patch<Contact>(wsPath(ws.id, `contacts/${contact.id}`), body)
            : await api.post<Contact>(wsPath(ws.id, "contacts"), body);
          toast.success(contact ? "Contact saved" : "Contact added");
          setOpen(false);
          await onSaved(saved);
        } catch (e) {
          applyNestedError(form, e);
        }
      })}>
        <FormError message={errors.root?.message} />
        <div className="grid gap-4 sm:grid-cols-2">
          <TextField label="First name" error={errors.first_name?.message} {...form.register("first_name")} />
          <TextField label="Last name" error={errors.last_name?.message} {...form.register("last_name")} />
        </div>
        <TextField label="Email" type="email" error={errors.email?.message} {...form.register("email")} />
        {!contact && <TextField label="Company" hint="Left blank, the email domain is used." error={errors.company_name?.message} {...form.register("company_name")} />}
        <TextField label="Job title" error={errors.job_title?.message} {...form.register("job_title")} />
        <TextField label="Seniority" error={errors.seniority?.message} {...form.register("seniority")} />
        <TextField label="Phone" error={errors.phone?.message} {...form.register("phone")} />
        <TextField label="LinkedIn profile" placeholder="linkedin.com/in/name" error={errors.linkedin_url?.message} {...form.register("linkedin_url")} />
        <SelectField label="Lawful basis for contact" options={LAWFUL_BASES} error={errors.lawful_basis?.message} {...form.register("lawful_basis")} />
        <TextField label="Where the details came from" error={errors.consent_source?.message} {...form.register("consent_source")} />
        <CustomInputs fields={fields} values={custom} onChange={setCustom} />
        <Button type="submit" variant="primary" permission="leads.write" loading={isSubmitting}>Save contact</Button>
      </form>
    </Drawer>
  );
}
