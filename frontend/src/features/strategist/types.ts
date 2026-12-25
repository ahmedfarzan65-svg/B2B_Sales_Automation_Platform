import type { Tone } from "@/components/ui";

export type Tier = "advisor" | "supervised" | "autonomous";
export const TIER_HELP: Record<Tier, string> = {
  advisor: "Advisor: suggests only, changes nothing",
  supervised: "Supervised: each change waits for your approval",
  autonomous: "Autonomous: allowed action types run without asking",
};
export const TIERS = Object.keys(TIER_HELP) as Tier[];

export interface Run {
  id: string;
  goal: string;
  trigger: string;
  autonomy_tier: Tier;
  status: "queued" | "running" | "completed" | "failed" | "cancelled";
  model_name: string;
  summary: string;
  suggestions: { title: string; detail: string; evidence?: string }[];
  spend: string;
  spend_cap: string;
  data_cap: number;
  actor: { id: string; name: string } | null;
  created_at: string;
}
export interface Approval {
  id: string;
  run_id: string;
  goal: string;
  action_type: string;
  proposed_payload: { tool: string; args: Record<string, string | number>; reason: string; edited?: boolean };
  preview: { before: Record<string, unknown>; after: Record<string, unknown> };
  fingerprint: string;
  status: string;
  comment: string;
  reviewed_by: { name: string } | null;
  reviewed_at: string | null;
  created_at: string;
}
export interface Action {
  id: string;
  run_id: string;
  tool_name: string;
  input: unknown;
  output: unknown;
  cost: string;
  status: string;
  can_undo: boolean;
  undone_at: string | null;
  created_at: string;
}
export interface Param { type: "str" | "int" | "uuid"; required?: boolean; min?: number; max?: number; choices?: string[] }
export interface Tool { name: string; description: string; writes: boolean; undo_supported: boolean; params: Record<string, Param> }
export interface Settings {
  autonomy_tier: Tier;
  autonomous_enabled: boolean;
  autonomous_actions: string[];
  per_run_spend_cap: number;
  data_cap: number;
  monthly_spend_cap: number;
}

export const statusTone = (s: string): Tone =>
  ["completed", "executed", "ok"].includes(s) ? "success"
    : ["failed", "blocked", "rejected"].includes(s) ? "danger"
      : ["queued", "running", "pending", "flagged", "expired"].includes(s) ? "warning" : "neutral";
