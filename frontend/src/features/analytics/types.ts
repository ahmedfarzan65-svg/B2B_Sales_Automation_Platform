export interface Daily { date: string; sent: number; replied: number; bounced: number }
export interface CampaignRow { id: string; name: string; status: string; sent: number; replied: number; bounced: number; reply_rate: number; bounce_rate: number }
export interface Campaigns { days: number; totals: Record<string, number>; rates: Record<string, number>; campaigns: CampaignRow[]; daily: Daily[] }
export interface FunnelData { stages: { key: string; label: string; count: number; conversion: number | null }[]; lost: number; suppressed: number }
export interface Breakdown { by: string; rows: Record<string, string | number>[] }
export interface Overview {
  ribbon: { key: string; label: string; count: number }[];
  unread_replies: number;
  replies_to_review: number;
  generated_at: string;
}
