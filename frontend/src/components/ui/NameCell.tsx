import { Avatar } from "@astryxdesign/core/Avatar";
import type { ReactNode } from "react";

/** A record's initials beside its name, so rows are found by eye. The name stays the accessible text. */
export function NameCell({ name, square, children }: { name: string; square?: boolean; children: ReactNode }) {
  return (
    <span className="flex min-w-0 items-center gap-2.5">
      <span aria-hidden className="shrink-0">
        <Avatar name={name} size="sm" shape={square ? "rounded" : "circle"} tooltip={false} />
      </span>
      <span className="min-w-0 truncate">{children}</span>
    </span>
  );
}
