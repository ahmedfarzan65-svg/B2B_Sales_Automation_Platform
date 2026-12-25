import { zodResolver } from "@hookform/resolvers/zod";
import { useQuery } from "@tanstack/react-query";
import { useState, type ReactElement } from "react";
import { Controller, useForm, useWatch } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import { Button, CheckboxField, Drawer, FormError, SelectField, TextField, toast } from "@/components/ui";
import { api, wsPath } from "@/lib/api";
import { formatNumber, humanize } from "@/lib/format";
import { LEAD_STATUSES, type LeadList } from "../prospecting/types";
import { applyNestedError } from "../prospecting/utils";
import { filterSchema, toDefinition, toParams, toValues } from "./filter";

const schema = z.object({
  name: z.string().trim().min(1, "Name the list.").max(120),
  list_type: z.enum(["static", "dynamic"]),
  flagged_purchased: z.boolean(),
  filter: filterSchema,
});
type Values = z.infer<typeof schema>;

export function ListForm({ list, trigger, onSaved }: {
  list?: LeadList;
  trigger: ReactElement;
  onSaved: (saved: LeadList) => unknown;
}) {
  const [open, setOpen] = useState(false);
  return (
    <Drawer open={open} onOpenChange={setOpen} trigger={trigger} title={list ? "Edit list" : "New list"}>
      {open && <Body list={list} onSaved={async (l) => {
        setOpen(false);
        await onSaved(l);
      }} />}
    </Drawer>
  );
}

function Body({ list, onSaved }: { list?: LeadList; onSaved: (l: LeadList) => unknown }) {
  const ws = useWorkspace();
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: {
      name: list?.name ?? "", list_type: list?.list_type ?? "static",
      flagged_purchased: list?.flagged_purchased ?? false, filter: toValues(list?.filter_definition),
    },
  });
  const { errors, isSubmitting } = form.formState;
  const dynamic = useWatch({ control: form.control, name: "list_type" }) === "dynamic";
  const values = useWatch({ control: form.control, name: "filter" });
  const valid = filterSchema.safeParse(values);
  const definition = valid.success ? toDefinition(valid.data) : null;
  const preview = useQuery({
    queryKey: ["ws", ws.id, "leads", "preview", definition],
    enabled: dynamic && definition !== null,
    queryFn: ({ signal }) => api.list(wsPath(ws.id, "leads"), { ...toParams(definition!), page_size: 1 }, signal),
  });
  const multi = (name: "filter.status" | "filter.email_status", legend: string, options: readonly string[]) => (
    <Controller control={form.control} name={name} render={({ field }) => (
      <fieldset>
        <legend className="mb-1 font-medium">{legend}</legend>
        <div className="flex flex-wrap gap-x-4 gap-y-1">
          {options.map((o) => (
            <CheckboxField key={o} label={humanize(o)} checked={(field.value as string[]).includes(o)}
              onCheckedChange={(on) => field.onChange(on === true ? [...field.value, o] : field.value.filter((v) => v !== o))} />
          ))}
        </div>
      </fieldset>
    )} />
  );
  const bound = (name: "min_score" | "max_score" | "employee_min" | "employee_max", label: string) => (
    <TextField label={label} inputMode="numeric" error={errors.filter?.[name]?.message} {...form.register(`filter.${name}`)} />
  );
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (v) => {
      const body = {
        name: v.name, flagged_purchased: v.flagged_purchased,
        ...(v.list_type === "dynamic" ? { filter_definition: toDefinition(v.filter) } : {}),
      };
      try {
        const saved = list
          ? await api.patch<LeadList>(wsPath(ws.id, `lists/${list.id}`), body)
          : await api.post<LeadList>(wsPath(ws.id, "lists"), { ...body, list_type: v.list_type });
        toast.success("List saved", saved.name);
        await onSaved(saved);
      } catch (e) {
        applyNestedError(form, e);
      }
    })}>
      <FormError message={errors.root?.message} />
      <TextField label="Name" error={errors.name?.message} {...form.register("name")} />
      <SelectField label="Type" disabled={Boolean(list)} {...form.register("list_type")}
        hint={dynamic ? "Members are whoever matches the filter right now." : "You choose the members by hand."}
        options={[{ value: "static", label: "Static" }, { value: "dynamic", label: "Dynamic (filter)" }]} />
      <Controller control={form.control} name="flagged_purchased" render={({ field }) => (
        <CheckboxField label="Contacts in this list were bought from a third party" checked={field.value}
          onCheckedChange={(v) => field.onChange(v === true)} />
      )} />
      {dynamic && (
        <div className="flex flex-col gap-4 border-t border-line pt-4">
          {multi("filter.status", "Status is any of", LEAD_STATUSES)}
          {multi("filter.email_status", "Email check is any of", ["valid", "risky", "invalid", "unknown"])}
          <div className="grid gap-3 sm:grid-cols-2">
            {bound("min_score", "Lowest score")}{bound("max_score", "Highest score")}
            {bound("employee_min", "Fewest employees")}{bound("employee_max", "Most employees")}
          </div>
          <TextField label="Industries" hint="Separate with commas." {...form.register("filter.industry")} />
          <TextField label="Locations" hint="Separate with commas." {...form.register("filter.geography")} />
          <TextField label="Tags" hint="Separate with commas." {...form.register("filter.tags")} />
          <TextField label="Search text" {...form.register("filter.q")} />
          <p role="status" className="font-medium">
            {preview.data ? `${formatNumber(preview.data.meta.total)} leads match now` : preview.error ? "The filter could not be checked." : "Checking matches"}
          </p>
        </div>
      )}
      <Button type="submit" variant="primary" permission="lists.write" loading={isSubmitting}>Save list</Button>
    </form>
  );
}
