import { zodResolver } from "@hookform/resolvers/zod";
import { Controller, useForm } from "react-hook-form";

import { Button, FormError, Panel, TextField } from "@/components/ui";
import { applyNestedError } from "../prospecting/utils";
import { ChipInput } from "../prospecting/ChipInput";
import {
  ATTRIBUTE_LABELS, draftSchema, LIST_KEYS, toDraft, WEIGHT_KEYS, type Attributes, type Draft, type Rationale,
} from "./model";

export function RationaleNote({ item }: { item?: Rationale[string] }) {
  if (!item?.text) return null;
  const pct = Math.round(item.confidence * 100);
  const level = pct >= 60 ? "High" : pct >= 40 ? "Medium" : "Low";
  return (
    <p className="text-[13px] text-muted">
      <span className={level === "Low" ? "font-medium text-warning" : "font-medium text-ink"}>{level} confidence ({pct}%).</span>{" "}
      {item.text}
      {item.sources.length > 0 && <span className="break-all"> Based on: {item.sources.join(", ")}.</span>}
    </p>
  );
}

/** The editable draft. Saving always creates a new version; earlier versions stay unchanged. */
export function IcpEditor({ attributes, rationale, weights, submitLabel, onSave }: {
  attributes: Attributes;
  rationale?: Rationale;
  weights?: Record<string, number>;
  submitLabel: string;
  onSave: (draft: Draft) => Promise<unknown>;
}) {
  const form = useForm<Draft>({ resolver: zodResolver(draftSchema), defaultValues: toDraft(attributes, weights) });
  const { errors, isSubmitting } = form.formState;
  return (
    <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit(async (d) => {
      try {
        await onSave(d);
      } catch (e) {
        applyNestedError(form, e);
      }
    })}>
      <FormError message={errors.root?.message} />
      <Panel title="Criteria" description="Edit anything that does not fit your market.">
        <div className="flex flex-col gap-5">
          {LIST_KEYS.map((key) => (
            <div key={key} className="flex flex-col gap-1.5">
              <Controller control={form.control} name={key} render={({ field }) => (
                <ChipInput label={ATTRIBUTE_LABELS[key]} value={field.value} onChange={field.onChange}
                  error={errors[key]?.message} placeholder="Type and press Enter" />
              )} />
              <RationaleNote item={rationale?.[key]} />
            </div>
          ))}
          <div className="flex flex-col gap-1.5">
            <div className="grid gap-4 sm:grid-cols-2">
              <TextField label={ATTRIBUTE_LABELS.employee_min} inputMode="numeric" error={errors.employee_min?.message} {...form.register("employee_min")} />
              <TextField label={ATTRIBUTE_LABELS.employee_max} inputMode="numeric" error={errors.employee_max?.message} {...form.register("employee_max")} />
            </div>
            <RationaleNote item={rationale?.employee_range} />
          </div>
        </div>
      </Panel>
      <details className="rounded-panel border border-line bg-surface px-5 py-3">
        <summary className="cursor-pointer font-medium">Fit score weights</summary>
        <p className="mt-2 text-[13px] text-muted">Higher numbers count for more. Exclude keywords subtract points.</p>
        <div className="mt-3 grid gap-3 sm:grid-cols-4">
          {WEIGHT_KEYS.map((k) => (
            <TextField key={k} type="number" min={0} max={100} label={ATTRIBUTE_LABELS[k]}
              error={errors.weights?.[k]?.message} {...form.register(`weights.${k}`, { valueAsNumber: true })} />
          ))}
        </div>
      </details>
      <div><Button type="submit" variant="primary" permission="icp.write" loading={isSubmitting}>{submitLabel}</Button></div>
    </form>
  );
}
