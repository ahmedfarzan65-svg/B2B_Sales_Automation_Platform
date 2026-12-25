export interface Person { id: string; name: string }
export interface Stage { id: string; name: string; sort_order: number; probability: string; kind: "open" | "won" | "lost" }
export interface Pipeline { id: string; name: string; is_default: boolean; stages: Stage[] }
export interface Deal {
  id: string;
  name: string;
  value: string;
  currency: string;
  close_date: string | null;
  company: Person;
  stage: Stage;
  owner: Person | null;
  contacts: (Person & { email: string })[];
  stage_changed_at: string;
  created_at: string;
}
export interface Task {
  id: string;
  title: string;
  kind: "todo" | "linkedin" | "call";
  status: "open" | "done" | "cancelled";
  due_at: string | null;
  notes: string;
  assignee: Person | null;
  contact_id: string | null;
  deal_id: string | null;
  completed_at: string | null;
}
export interface Note { id: string; body: string; author: Person | null; created_at: string }
export interface Activity { id: string; activity_type: string; summary: string; actor: Person | null; occurred_at: string }
