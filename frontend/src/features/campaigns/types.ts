import type { SendWindow } from "@/auth/workspace";

export type CampaignStatus = "draft" | "scheduled" | "running" | "paused" | "completed" | "archived";
export type NodeType = "start" | "email" | "wait" | "condition" | "sms" | "linkedin_task" | "call_task" | "end";

export interface SeqNode {
  id: string;
  type: NodeType;
  data: Record<string, unknown>;
  position?: { x: number; y: number };
}
export interface SeqEdge {
  id: string;
  source: string;
  target: string;
  branch?: "yes" | "no" | null | "";
}
export interface Graph {
  nodes: SeqNode[];
  edges: SeqEdge[];
}

export interface Campaign {
  id: string;
  name: string;
  status: CampaignStatus;
  icp_version: string | null;
  audience_list: string | null;
  mailbox_ids: string[];
  send_window: SendWindow;
  timezone: string;
  track_opens: boolean;
  track_clicks: boolean;
  cooldown_days: number;
  start_at: string | null;
  pause_reason: string;
  created_at: string;
}
export interface CampaignDetail extends Campaign {
  graph: Graph;
  sequence_version: number;
  enrollment_counts: Record<string, number>;
}
export interface Summary {
  id: string;
  sent: number;
  replied: number;
  bounced: number;
}
export interface Report {
  valid: boolean;
  errors: string[];
  warnings: string[];
}
export interface DryRun extends Report {
  eligible_count: number;
  blocked_count: number;
  blocked_reasons: Record<string, number>;
  samples: { lead_id: string; email: string | null; eligible: boolean; reason: string | null; subject?: string; body?: string }[];
  sending_days: number;
  first_send_at: string | null;
  last_first_touch_at: string | null;
}
export interface Metrics {
  scheduled: number; sent: number; delivered: number; opened: number; clicked: number;
  replied: number; bounced: number; unsubscribed: number; complaints: number;
}
export interface LeadListRow {
  id: string;
  name: string;
  list_type: "static" | "dynamic";
  flagged_purchased: boolean;
  lead_count: number;
}
export interface MailboxOption {
  id: string;
  email: string;
  provider: string;
  status: string;
  todays_cap: number;
  health_score: string | number;
  domain_authenticated: boolean | null;
}

export const STATUS_TONE: Record<CampaignStatus, "neutral" | "accent" | "success" | "warning" | "danger"> = {
  draft: "neutral", scheduled: "accent", running: "success", paused: "warning", completed: "neutral", archived: "neutral",
};
