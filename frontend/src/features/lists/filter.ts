import { z } from "zod";

import { LEAD_STATUSES } from "../prospecting/types";
import { splitList } from "../prospecting/utils";

const number = z.string().regex(/^\d*$/, "Enter a whole number.");
export const filterSchema = z.object({
  status: z.array(z.enum(LEAD_STATUSES)),
  email_status: z.array(z.enum(["valid", "risky", "invalid", "unknown"])),
  min_score: number, max_score: number, employee_min: number, employee_max: number,
  industry: z.string(), geography: z.string(), tags: z.string(), q: z.string(),
}).superRefine((v, ctx) => {
  for (const [lo, hi] of [["min_score", "max_score"], ["employee_min", "employee_max"]] as const) {
    if (v[lo] && v[hi] && Number(v[lo]) > Number(v[hi])) {
      ctx.addIssue({ code: "custom", path: [hi], message: "Must be at least the minimum." });
    }
  }
});
export type FilterValues = z.infer<typeof filterSchema>;

const text = (v: unknown) => (Array.isArray(v) ? v.join(", ") : v === undefined || v === null ? "" : String(v));
const array = (v: unknown) => (Array.isArray(v) ? v : text(v) ? splitList(text(v)) : []);

export function toValues(d: Record<string, unknown> = {}): FilterValues {
  return {
    status: array(d.status) as FilterValues["status"],
    email_status: array(d.email_status) as FilterValues["email_status"],
    min_score: text(d.min_score), max_score: text(d.max_score),
    employee_min: text(d.employee_min), employee_max: text(d.employee_max),
    industry: text(d.industry), geography: text(d.geography), tags: text(d.tags), q: text(d.q),
  };
}

/** Server filter_definition, without empty entries. */
export function toDefinition(v: FilterValues): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [key, value] of Object.entries(v)) {
    if (Array.isArray(value)) {
      if (value.length) out[key] = value;
    } else if (value.trim()) {
      out[key] = key === "q" ? value.trim()
        : ["industry", "geography", "tags"].includes(key) ? splitList(value) : Number(value);
    }
  }
  return out;
}

export const toParams = (d: Record<string, unknown>) =>
  Object.fromEntries(Object.entries(d).map(([k, v]) => [k, Array.isArray(v) ? v.join(",") : String(v)]));
