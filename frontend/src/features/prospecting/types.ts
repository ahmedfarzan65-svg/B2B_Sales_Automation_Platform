/** Wire shapes of the DATA modules (companies, contacts, leads, lists, ICP). */
export type EmailStatus = "valid" | "risky" | "invalid" | "unknown";
export const LEAD_STATUSES = ["new", "contacted", "replied", "won", "lost", "suppressed"] as const;
export type LeadStatus = (typeof LEAD_STATUSES)[number];

export interface Company {
  id: string;
  name: string;
  domain: string | null;
  website_url: string;
  industry: string;
  employee_count: number | null;
  revenue_band: string;
  geography: string;
  description: string;
  attributes: Record<string, unknown>;
  contact_count?: number;
  created_at: string;
  updated_at: string;
}

export interface Provenance {
  field: string;
  provider: string;
  confidence: number;
  source_url: string;
  retrieved_at: string;
  sandbox: boolean;
}

export interface Contact {
  id: string;
  company: { id: string; name: string; domain: string | null } | null;
  first_name: string;
  last_name: string;
  job_title: string;
  seniority: string;
  email: string | null;
  email_status: EmailStatus;
  phone: string;
  linkedin_url: string;
  lawful_basis: string;
  consent_source: string;
  attributes: Record<string, unknown>;
  quality_score: number;
  created_at: string;
  updated_at: string;
}

export interface Lead {
  id: string;
  contact: {
    id: string;
    first_name: string;
    last_name: string;
    email: string | null;
    email_status: EmailStatus;
    job_title: string;
    phone: string;
    linkedin_url: string;
    quality_score: number;
  } | null;
  company: {
    id: string;
    name: string;
    domain: string | null;
    industry: string;
    geography: string;
    employee_count: number | null;
  } | null;
  owner: { id: string; name: string } | null;
  icp_version_id: string | null;
  status: LeadStatus;
  score: number;
  fit_score: number;
  engagement_score: number;
  tags: string[];
  source: string;
  created_at: string;
  updated_at: string;
}

export interface LeadList {
  id: string;
  name: string;
  list_type: "static" | "dynamic";
  filter_definition: Record<string, unknown>;
  flagged_purchased: boolean;
  lead_count: number;
  created_at: string;
}

export interface CustomField {
  id: string;
  entity_type: "company" | "contact";
  key: string;
  label: string;
  field_type: "text" | "number" | "date" | "bool";
}

export const leadName = (l: Lead) =>
  `${l.contact?.first_name ?? ""} ${l.contact?.last_name ?? ""}`.trim()
  || l.contact?.email || l.company?.name || "Unnamed lead";

export const personName = (p: { first_name: string; last_name: string; email?: string | null }) =>
  `${p.first_name} ${p.last_name}`.trim() || p.email || "Unnamed contact";
