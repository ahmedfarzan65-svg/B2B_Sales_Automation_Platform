import type { SendWindow } from "@/auth/workspace";

export interface Mailbox {
  id: string;
  provider: "sandbox" | "smtp" | "google" | "microsoft";
  email: string;
  sender_name: string;
  daily_limit: number;
  warmup_enabled: boolean;
  warmup_start: number;
  warmup_step: number;
  warmup_started_at: string;
  sending_window: SendWindow;
  status: "active" | "paused" | "error" | "disconnected";
  pause_reason: string;
  health_score: string;
  throttle_factor: string;
  todays_cap: number;
  domain_authenticated: boolean | null;
  last_synced_at: string | null;
}

export interface DnsRecord { type: string; host: string; found: string[]; recommended: string; message: string }
export interface Domain {
  id: string;
  domain: string;
  dkim_selector: string;
  spf_status: string;
  dkim_status: string;
  dmarc_status: string;
  records: Partial<Record<"spf" | "dkim" | "dmarc", DnsRecord>>;
  last_checked_at: string | null;
}
export const PROVIDER_LABEL = { sandbox: "Sandbox", smtp: "SMTP and IMAP", google: "Google", microsoft: "Microsoft" } as const;
