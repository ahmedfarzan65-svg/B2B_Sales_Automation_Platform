import type { FieldValues, Path, UseFormReturn } from "react-hook-form";

import { errorMessage, isApiError } from "./api";

/** Puts server field errors on their fields; anything left over becomes errors.root. */
export function applyApiError<T extends FieldValues>(form: UseFormReturn<T>, error: unknown) {
  const unmatched: string[] = [];
  let matched = 0;
  if (isApiError(error)) {
    const values = form.getValues() as Record<string, unknown>;
    for (const [name, messages] of Object.entries(error.fields)) {
      if (name in values) {
        form.setError(name as Path<T>, { type: "server", message: messages.join(" ") });
        matched += 1;
      } else unmatched.push(...messages);
    }
  }
  if (unmatched.length || !matched) {
    form.setError("root", { type: "server", message: unmatched.join(" ") || errorMessage(error) });
  }
}
