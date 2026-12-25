import type { CustomField } from "./types";

export const customValues = (attributes: Record<string, unknown>) =>
  Object.fromEntries(Object.entries((attributes.custom as Record<string, unknown> | undefined) ?? {})
    .map(([k, v]) => [k, String(v)]));

/** Sends only fields that have a definition; an emptied one is cleared with null. */
export const customPayload = (fields: CustomField[], values: Record<string, string>, before: Record<string, string>) =>
  Object.fromEntries(fields.filter((f) => (values[f.key] ?? "") !== (before[f.key] ?? ""))
    .map((f) => [f.key, values[f.key] === "" ? null : values[f.key]]));
