import type { ReactNode } from "react";

import { useCan } from "./workspace";

/** Renders children only when the role allows it. Prefer `<Button permission>` to disable with a reason. */
export function Can({ permission, children, fallback = null }: {
  permission: string;
  children: ReactNode;
  fallback?: ReactNode;
}) {
  return useCan(permission) ? <>{children}</> : <>{fallback}</>;
}
