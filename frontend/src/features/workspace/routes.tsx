import { ChartColumn, ScrollText, Settings, Users } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/workspace", load: () => import("./WorkspaceSettings"), nav: { group: "Workspace", label: "Workspace settings", icon: Settings, order: 10 } },
  { path: "settings/members", permission: "members.read", load: () => import("./Members"), nav: { group: "Workspace", label: "Members", icon: Users, order: 20 } },
  { path: "settings/audit", permission: "audit.read", load: () => import("./AuditLog"), nav: { group: "Workspace", label: "Audit log", icon: ScrollText, order: 30 } },
  { path: "settings/usage", permission: "usage.read", load: () => import("./Usage"), nav: { group: "Workspace", label: "Usage", icon: ChartColumn, order: 40 } },
  { path: "settings/security", load: () => import("./Security") },
]);
