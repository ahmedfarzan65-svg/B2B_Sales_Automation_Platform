export interface Run {
  id: string;
  status: "queued" | "running" | "completed" | "partial" | "failed" | "cancelled" | "budget_stopped";
  fields: string[];
  provider_mode: string;
  provider_order: string[];
  budget_cap: number;
  estimated_cost: number;
  actual_cost: number;
  processed: number;
  total: number;
  created_at: string;
  completed_at: string | null;
}
export const ACTIVE = ["queued", "running"];

export interface Estimate {
  estimate_id: string;
  lead_count: number;
  leads_needing_data: number;
  estimated_cost: number;
  max_cost: number;
  cache_hits: number;
  providers: { provider: string; sandbox: boolean; unit_cost: number; hit_rate: number }[];
  budget: { cap: number; used: number; reserved: number; available: number };
  note: string;
}

export interface Column {
  id: string;
  name: string;
  kind: "formula" | "ai" | "http" | "lookup";
  config: Record<string, string>;
}

export const FIELD_LABELS: Record<string, string> = {
  verified_email: "Verified email", phone: "Phone", job_title: "Job title", seniority: "Seniority",
  linkedin_url: "LinkedIn profile", company_size: "Company size", industry: "Industry", geography: "Location",
  revenue_band: "Revenue band", tech_stack: "Technology used", description: "Company description",
};

export const MODES = [
  { value: "hit_rate_per_cost", label: "Best value first (recommended)" },
  { value: "fixed", label: "Fixed order" },
  { value: "random", label: "Random order" },
];
