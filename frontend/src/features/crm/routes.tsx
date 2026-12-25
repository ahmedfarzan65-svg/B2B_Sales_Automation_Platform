import { Kanban, ListChecks, Target, Zap } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "pipeline", permission: "crm.read", load: () => import("./Pipeline"), nav: { group: "CRM", label: "Pipeline", icon: Kanban, order: 10 } },
  { path: "pipeline/deals/:dealId", permission: "crm.read", load: () => import("./DealDetail") },
  { path: "tasks", permission: "crm.read", load: () => import("./Tasks"), nav: { group: "CRM", label: "Tasks", icon: ListChecks, order: 20 } },
  { path: "lead-scoring", permission: "crm.read", load: () => import("./LeadScoring"), nav: { group: "CRM", label: "Lead scoring", icon: Target, order: 30 } },
  { path: "automations", permission: "crm.read", load: () => import("./Automations"), nav: { group: "CRM", label: "Automations", icon: Zap, order: 40 } },
]);
