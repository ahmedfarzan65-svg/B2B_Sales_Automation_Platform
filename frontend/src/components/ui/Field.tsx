/** Labelled controls with hint and error wiring. Spread react-hook-form's register() onto them. */
import * as CheckboxPrimitive from "@radix-ui/react-checkbox";
import * as SwitchPrimitive from "@radix-ui/react-switch";
import { Check, CircleAlert } from "lucide-react";
import { useId, type ComponentProps, type ReactNode } from "react";

import { cn } from "@/lib/cn";

export const controlStyles =
  "w-full min-w-0 rounded-control border border-line-strong bg-surface px-3 text-ink placeholder:text-muted/80 aria-invalid:border-danger disabled:bg-paper disabled:text-muted read-only:bg-paper";

interface FieldBase {
  label: ReactNode;
  hint?: ReactNode;
  error?: string;
  className?: string;
}

interface AriaProps {
  id: string;
  "aria-invalid"?: boolean;
  "aria-describedby"?: string;
}

export function Field({ label, hint, error, className, children }: FieldBase & {
  children: (props: AriaProps) => ReactNode;
}) {
  const id = useId();
  const describedBy = error ? `${id}-error` : hint ? `${id}-hint` : undefined;
  return (
    <div className={cn("flex flex-col gap-1.5", className)}>
      <label htmlFor={id} className="font-medium">{label}</label>
      {children({ id, "aria-invalid": error ? true : undefined, "aria-describedby": describedBy })}
      {error ? (
        <p id={`${id}-error`} className="flex gap-1.5 text-[13px] text-danger">
          <CircleAlert className="mt-0.5 size-3.5 shrink-0" aria-hidden />{error}
        </p>
      ) : hint ? (
        <p id={`${id}-hint`} className="text-[13px] text-muted">{hint}</p>
      ) : null}
    </div>
  );
}

export function TextField({ label, hint, error, className, ...props }: FieldBase & ComponentProps<"input">) {
  return (
    <Field label={label} hint={hint} error={error} className={className}>
      {(aria) => <input {...aria} className={cn(controlStyles, "h-9")} {...props} />}
    </Field>
  );
}

export function TextareaField({ label, hint, error, className, ...props }: FieldBase & ComponentProps<"textarea">) {
  return (
    <Field label={label} hint={hint} error={error} className={className}>
      {(aria) => <textarea rows={4} {...aria} className={cn(controlStyles, "py-2")} {...props} />}
    </Field>
  );
}

export function SelectField({ label, hint, error, className, options, ...props }: FieldBase &
  ComponentProps<"select"> & { options: ReadonlyArray<{ value: string; label: string; disabled?: boolean }> }) {
  return (
    <Field label={label} hint={hint} error={error} className={className}>
      {(aria) => (
        <select {...aria} className={cn(controlStyles, "h-9 pr-8")} {...props}>
          {options.map((o) => <option key={o.value} value={o.value} disabled={o.disabled}>{o.label}</option>)}
        </select>
      )}
    </Field>
  );
}

export function Checkbox({ className, ...props }: ComponentProps<typeof CheckboxPrimitive.Root>) {
  return (
    <CheckboxPrimitive.Root
      className={cn("flex size-4 shrink-0 items-center justify-center rounded-control border border-line-strong bg-surface data-[state=checked]:border-accent data-[state=checked]:bg-accent data-[state=indeterminate]:border-accent data-[state=indeterminate]:bg-accent", className)}
      {...props}
    >
      <CheckboxPrimitive.Indicator className="text-white">
        {props.checked === "indeterminate"
          ? <span className="block h-0.5 w-2 bg-white" />
          : <Check className="size-3" strokeWidth={3} />}
      </CheckboxPrimitive.Indicator>
    </CheckboxPrimitive.Root>
  );
}

export function CheckboxField({ label, hint, ...props }: { label: ReactNode; hint?: ReactNode } &
  ComponentProps<typeof CheckboxPrimitive.Root>) {
  const id = useId();
  return (
    <div className="flex gap-2.5">
      <Checkbox id={id} className="mt-0.5" {...props} />
      <div>
        <label htmlFor={id}>{label}</label>
        {hint && <p className="text-[13px] text-muted">{hint}</p>}
      </div>
    </div>
  );
}

export function SwitchField({ label, hint, ...props }: { label: ReactNode; hint?: ReactNode } &
  ComponentProps<typeof SwitchPrimitive.Root>) {
  const id = useId();
  return (
    <div className="flex items-start justify-between gap-4">
      <div>
        <label htmlFor={id} className="font-medium">{label}</label>
        {hint && <p className="text-[13px] text-muted">{hint}</p>}
      </div>
      <SwitchPrimitive.Root id={id} className="h-5 w-9 shrink-0 rounded-full bg-line-strong transition-colors data-[state=checked]:bg-accent" {...props}>
        <SwitchPrimitive.Thumb className="block size-4 translate-x-0.5 rounded-full bg-white transition-transform data-[state=checked]:translate-x-4.5" />
      </SwitchPrimitive.Root>
    </div>
  );
}

export function FormError({ message }: { message?: string }) {
  if (!message) return null;
  return (
    <p role="alert" className="flex gap-2 rounded-control border border-danger/30 bg-danger-soft px-3 py-2 text-danger">
      <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{message}
    </p>
  );
}
