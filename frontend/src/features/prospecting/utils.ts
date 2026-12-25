import { useQuery } from "@tanstack/react-query";
import type { FieldValues, Path, UseFormReturn } from "react-hook-form";

import { useWorkspace } from "@/auth/workspace";
import { api, isApiError, wsPath } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import type { CustomField, LeadList } from "./types";

/** Only http(s) links from external data are ever rendered as links. */
export const safeUrl = (url: string | null | undefined) => (url && /^https?:\/\//i.test(url) ? url : undefined);

export const opts = (values: readonly string[], label: (v: string) => string = (v) => v) =>
  values.map((value) => ({ value, label: label(value) }));

export const splitList = (value: string) =>
  [...new Set(value.split(/[,;\n]/).map((v) => v.trim()).filter(Boolean))];

/** Spreadsheet-safe CSV for client-side downloads (formula injection guard). */
export function toCsv(rows: (string | number | null | undefined)[][]) {
  return rows.map((r) => r.map((v) => {
    let s = String(v ?? "");
    if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
    return `"${s.replace(/"/g, '""')}"`;
  }).join(",")).join("\r\n");
}

export function saveText(filename: string, text: string) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

/** Server errors named like "attributes.employee_min" or "config.url" onto form fields called by their last part. */
export function applyNestedError<T extends FieldValues>(form: UseFormReturn<T>, error: unknown) {
  if (isApiError(error)) {
    const values = form.getValues() as Record<string, unknown>;
    const entries = Object.entries(error.fields);
    const matched = entries.filter(([k]) => (k.split(".").pop() ?? k) in values);
    if (matched.length) {
      for (const [k, m] of matched) {
        form.setError((k.split(".").pop() ?? k) as Path<T>, { type: "server", message: m.join(" ") });
      }
      return;
    }
  }
  applyApiError(form, error);
}

export function useCustomFields(entity?: CustomField["entity_type"]) {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "custom-fields", entity ?? "all"],
    queryFn: ({ signal }) =>
      api.get<CustomField[]>(wsPath(ws.id, "custom-fields"), entity ? { entity_type: entity } : undefined, signal),
  });
}

export function useLists() {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "lists", "all"],
    queryFn: ({ signal }) => api.list<LeadList>(wsPath(ws.id, "lists"), { page_size: 200 }, signal),
  });
}

export interface IcpSummary {
  id: string;
  name: string;
  status: "draft" | "active" | "archived";
  current_version: number;
}

export function useIcpOptions() {
  const ws = useWorkspace();
  return useQuery({
    queryKey: ["ws", ws.id, "icps", "options"],
    queryFn: ({ signal }) => api.list<IcpSummary>(wsPath(ws.id, "icps"), { page_size: 200 }, signal),
  });
}
