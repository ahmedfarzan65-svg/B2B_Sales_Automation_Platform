/** Create or edit a deal. */
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent, type ReactElement } from "react";

import { useWorkspace } from "@/auth/workspace";
import { Button, Dialog, FormError, SelectField, TextField, toast } from "@/components/ui";
import { api, errorMessage, isApiError, wsPath } from "@/lib/api";
import { RecordPicker, type Picked } from "./RecordPicker";
import { useMembers } from "./queries";
import type { Deal, Stage } from "./types";

export function DealDialog({ deal, stages, trigger, onSaved }: {
  deal?: Deal;
  stages?: Stage[];
  trigger: ReactElement;
  onSaved?: (deal: Deal) => void;
}) {
  const ws = useWorkspace();
  const qc = useQueryClient();
  const members = useMembers();
  const [open, setOpen] = useState(false);
  const initial = () => ({
    name: deal?.name ?? "", value: deal ? deal.value : "", currency: deal?.currency ?? "USD",
    close_date: deal?.close_date ?? "", owner_id: deal?.owner?.id ?? "", stage_id: stages?.[0]?.id ?? "",
  });
  const [form, setForm] = useState(initial);
  const [company, setCompany] = useState<Picked[]>([]);
  const [contacts, setContacts] = useState<Picked[]>([]);
  const [missing, setMissing] = useState<Record<string, string>>({});

  const save = useMutation({
    mutationFn: () => {
      const body = {
        name: form.name.trim(), value: form.value || "0", currency: form.currency.toUpperCase(),
        close_date: form.close_date || null, contact_ids: contacts.map((c) => c.id),
        ...(form.owner_id ? { owner_id: form.owner_id } : {}),
      };
      return deal
        ? api.patch<Deal>(wsPath(ws.id, `deals/${deal.id}`), body)
        : api.post<Deal>(wsPath(ws.id, "deals"), { ...body, company_id: company[0]!.id, ...(form.stage_id ? { stage_id: form.stage_id } : {}) });
    },
    onSuccess: (saved) => {
      toast.success(deal ? "Deal saved" : "Deal created", saved.name);
      setOpen(false);
      void qc.invalidateQueries({ queryKey: ["ws", ws.id] });
      onSaved?.(saved);
    },
  });
  const change = (next: boolean) => {
    setOpen(next);
    if (next) {
      setForm(initial());
      setCompany([]);
      setContacts(deal?.contacts.map((c) => ({ id: c.id, label: c.name })) ?? []);
      setMissing({});
      save.reset();
    }
  };
  const submit = (e: FormEvent) => {
    e.preventDefault();
    const errors: Record<string, string> = {};
    if (!form.name.trim()) errors.name = "Name the deal.";
    if (!deal && company.length === 0) errors.company = "Choose the company.";
    if (contacts.length === 0) errors.contacts = "Choose at least one contact.";
    if (form.value && Number(form.value) < 0) errors.value = "Value cannot be negative.";
    if (!/^[A-Za-z]{3}$/.test(form.currency)) errors.currency = "Use a three-letter code.";
    setMissing(errors);
    if (Object.keys(errors).length === 0) save.mutate();
  };
  const field = (key: keyof ReturnType<typeof initial>) => ({
    value: form[key], error: missing[key] ?? (isApiError(save.error) ? save.error.fields[key]?.join(" ") : undefined),
    onChange: (e: { target: { value: string } }) => setForm((f) => ({ ...f, [key]: e.target.value })),
  });

  return (
    <Dialog open={open} onOpenChange={change} trigger={trigger} title={deal ? "Edit deal" : "New deal"}>
      <form noValidate onSubmit={submit} className="flex flex-col gap-4">
        <FormError message={save.isError ? errorMessage(save.error) : undefined} />
        <TextField label="Deal name" maxLength={160} {...field("name")} />
        {!deal && <RecordPicker resource="companies" label="Company" value={company} onChange={setCompany} error={missing.company} />}
        <RecordPicker resource="contacts" label="Contacts" multiple value={contacts} onChange={setContacts} error={missing.contacts} />
        <div className="grid grid-cols-[1fr_6rem] gap-3">
          <TextField label="Value" type="number" min={0} step="0.01" {...field("value")} />
          <TextField label="Currency" maxLength={3} {...field("currency")} />
        </div>
        <TextField label="Expected close date" type="date" {...field("close_date")} />
        {!deal && stages && <SelectField label="Stage" options={stages.map((s) => ({ value: s.id, label: s.name }))} {...field("stage_id")} />}
        <SelectField label="Owner" {...field("owner_id")}
          options={[{ value: "", label: deal ? "Unchanged" : "Me" }, ...(members.data ?? []).map((m) => ({ value: m.user_id, label: m.name || m.email }))]} />
        <Button type="submit" variant="primary" loading={save.isPending}>{deal ? "Save deal" : "Create deal"}</Button>
      </form>
    </Dialog>
  );
}
