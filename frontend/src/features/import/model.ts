export interface RowError { row: number; field: string | null; reason: string }

export interface Preview {
  preview_id: string;
  filename: string;
  headers: string[];
  mapping: Record<string, string>;
  targets: string[];
  total_rows: number;
  valid_rows: number;
  rejected_rows: number;
  duplicate_rows: number;
  errors: RowError[];
  sample: { row: number; data: Record<string, string>; existing: boolean }[];
}

export interface CommitResult {
  created_leads: number;
  created_contacts: number;
  created_companies: number;
  updated: number;
  skipped: number;
  rejected_rows: number;
  errors: RowError[];
  conflicts: { row: number; contact_id: string; field: string; current: string; incoming: string }[];
  list_id: string | null;
}

export interface CompanyResult {
  created: number;
  matched: number;
  rejected_rows: number;
  errors: RowError[];
}

export const DEDUPE = [
  { value: "merge_review", label: "Fill blanks and show differences", help: "Recommended. Existing values are kept and listed for you to review." },
  { value: "skip", label: "Skip them", help: "Existing records are left exactly as they are." },
  { value: "merge", label: "Fill blanks only", help: "Empty fields are filled from the file." },
  { value: "overwrite", label: "Overwrite with the file", help: "Values in the file replace existing ones." },
];

export const MAX_BYTES = 5 * 1024 * 1024;

export function checkFile(file: File | undefined): string | undefined {
  if (!file) return "Choose a file.";
  if (!/\.(csv|tsv|txt|xlsx)$/i.test(file.name)) return "Upload a .csv or .xlsx file.";
  if (file.size > MAX_BYTES) return "The file is larger than 5 MB.";
  if (file.size === 0) return "The file is empty.";
  return undefined;
}
