import { SelectField, TextField } from "@/components/ui";
import type { CustomField } from "./types";

export function CustomInputs({ fields, values, onChange }: {
  fields: CustomField[];
  values: Record<string, string>;
  onChange: (next: Record<string, string>) => void;
}) {
  return (
    <>
      {fields.map((f) => {
        const value = values[f.key] ?? "";
        const set = (v: string) => onChange({ ...values, [f.key]: v });
        return f.field_type === "bool" ? (
          <SelectField key={f.id} label={f.label} value={value} onChange={(e) => set(e.target.value)}
            options={[{ value: "", label: "Not set" }, { value: "true", label: "Yes" }, { value: "false", label: "No" }]} />
        ) : (
          <TextField key={f.id} label={f.label} value={value} onChange={(e) => set(e.target.value)}
            type={f.field_type === "date" ? "date" : f.field_type === "number" ? "number" : "text"} />
        );
      })}
    </>
  );
}
