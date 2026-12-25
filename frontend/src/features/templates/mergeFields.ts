/** The only merge fields the backend accepts (campaigns/content.py). */
export const MERGE_FIELDS = [
  "first_name", "last_name", "full_name", "job_title", "email", "company_name", "industry",
  "geography", "company_domain", "employee_count",
] as const;

export interface Template {
  id: string;
  name: string;
  subject: string;
  body: string;
  variant: "manual" | "ai_grounded" | "ai_ungrounded";
  claims: { claim: string; field: string; value: string }[];
  spam_score: string | number;
  created_at: string;
  updated_at: string;
}

export interface Preview {
  subject: string;
  body: string;
  unfilled: string[];
  spam_score: number;
  spam_reasons: string[];
}

export function unknownFields(...texts: string[]) {
  const found = new Set<string>();
  for (const t of texts) {
    for (const m of t.matchAll(/\{\{\s*([A-Za-z0-9_]+)\s*(?:\|[^{}]*)?\}\}/g)) {
      if (!(MERGE_FIELDS as readonly string[]).includes(m[1]!)) found.add(m[1]!);
    }
  }
  return [...found];
}

/** Inserts text at the caret of a controlled input and returns the new value and caret. */
export function insertAt(value: string, start: number, end: number, text: string) {
  return { value: value.slice(0, start) + text + value.slice(end), caret: start + text.length };
}
