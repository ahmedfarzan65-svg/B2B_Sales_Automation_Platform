import { Kanban, ListChecks, Target } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "pipeline", permission: "crm.read", load: () => import("./Pipeline"), nav: { group: "CRM", label: "Pipeline", icon: Kanban, order: 10 } },
  { path: "pipeline/deals/:dealId", permission: "crm.read", load: () => import("./DealDetail") },
  { path: "tasks", permission: "crm.read", load: () => import("./Tasks"), nav: { group: "CRM", label: "Tasks", icon: ListChecks, order: 20 } },
  { path: "lead-scoring", permission: "crm.read", load: () => import("./LeadScoring"), nav: { group: "CRM", label: "Lead scoring", icon: Target, order: 30 } },
]);
