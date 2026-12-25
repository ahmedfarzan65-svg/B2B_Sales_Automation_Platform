import { z } from "zod";

export const LIST_KEYS = ["industries", "geographies", "job_titles", "seniorities", "keywords", "negative_keywords",
  "revenue_bands", "tech_stack", "funding_stages"] as const;
export type ListKey = (typeof LIST_KEYS)[number];

export type Attributes = Partial<Record<ListKey, string[]>> & { employee_min?: number; employee_max?: number };
export type Rationale = Record<string, { text: string; confidence: number; sources: string[] }>;

export const ATTRIBUTE_LABELS: Record<string, string> = {
  industries: "Industries", geographies: "Geographies", job_titles: "Buyer job titles", seniorities: "Seniority",
  keywords: "Keywords", negative_keywords: "Exclude keywords", revenue_bands: "Revenue bands",
  tech_stack: "Technology used", funding_stages: "Funding stage", employee_range: "Company size",
  employee_min: "Fewest employees", employee_max: "Most employees",
};
export const WEIGHT_KEYS = ["industries", "employee_range", "geographies", "keywords", "tech_stack",
  "revenue_bands", "funding_stages", "negative_keywords"] as const;

export interface Version {
  id: string;
  version_no: number;
  attributes: Attributes;
  rationale: Rationale;
  weights: Record<string, number>;
  model_name: string;
  created_at: string;
}

export interface Job {
  job_id: string;
  icp_id: string;
  status: "queued" | "running" | "done" | "failed";
  error: string;
  created_at: string;
  result: null | {
    attributes: Attributes;
    rationale: Rationale;
    weights: Record<string, number>;
    warnings: string[];
    model: string;
    sources: { id: string; url: string; status: string }[];
  };
}

export interface Persona { name: string; job_titles: string[]; seniorities: string[]; notes: string }

export interface IcpDetailData {
  personas: Persona[];
  id: string;
  name: string;
  status: "draft" | "active" | "archived";
  website_url: string;
  description: string;
  current_version: number;
  created_at: string;
  version: Version | null;
  seeds: { id: string; name: string }[];
  sources: { id: string; url: string; type: string; status: string; retrieved_at: string; excerpt: string }[];
  latest_job: { id: string; status: Job["status"]; error: string } | null;
}

const list = z.array(z.string().max(80)).max(30, "Keep at most 30 values.");
const count = z.string().regex(/^\d*$/, "Enter a whole number.").refine((v) => Number(v || 0) <= 10_000_000, "Too large.");

export const draftSchema = z.object({
  industries: list, geographies: list, job_titles: list, seniorities: list, keywords: list,
  negative_keywords: list, revenue_bands: list, tech_stack: list, funding_stages: list,
  employee_min: count, employee_max: count,
  weights: z.record(z.string(), z.number({ error: "Enter a number." }).min(0).max(100, "At most 100.")),
}).superRefine((v, ctx) => {
  if (v.employee_min && v.employee_max && Number(v.employee_min) > Number(v.employee_max)) {
    ctx.addIssue({ code: "custom", path: ["employee_max"], message: "Must be at least the minimum." });
  }
  if (!LIST_KEYS.some((k) => v[k].length) && !Number(v.employee_min) && !Number(v.employee_max)) {
    ctx.addIssue({ code: "custom", path: ["industries"], message: "Give at least one criterion." });
  }
});
export type Draft = z.infer<typeof draftSchema>;

export function toDraft(a: Attributes, weights: Record<string, number> = {}): Draft {
  return {
    ...(Object.fromEntries(LIST_KEYS.map((k) => [k, a[k] ?? []])) as Record<ListKey, string[]>),
    employee_min: a.employee_min ? String(a.employee_min) : "",
    employee_max: a.employee_max ? String(a.employee_max) : "",
    weights: Object.fromEntries(WEIGHT_KEYS.map((k) => [k, weights[k] ?? 0])),
  };
}

export function toAttributes(d: Draft): Attributes {
  const out: Attributes = {};
  for (const k of LIST_KEYS) if (d[k].length) out[k] = d[k];
  if (Number(d.employee_min)) out.employee_min = Number(d.employee_min);
  if (Number(d.employee_max)) out.employee_max = Number(d.employee_max);
  return out;
}

export const DEFAULT_WEIGHTS: Record<string, number> = {
  industries: 30, employee_range: 20, geographies: 15, keywords: 20, tech_stack: 10, revenue_bands: 5,
  funding_stages: 5, negative_keywords: 25,
};
