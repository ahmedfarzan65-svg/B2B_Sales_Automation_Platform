import { BookOpen, ClipboardCheck, Gauge, History, Sparkle } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "strategist", permission: "strategist.read", load: () => import("./Strategist"), nav: { group: "Strategist", label: "Strategist", icon: Sparkle, order: 10 } },
  { path: "strategist/runs/:runId", permission: "strategist.read", load: () => import("./RunDetail") },
  { path: "strategist/approvals", permission: "strategist.read", load: () => import("./Approvals"), nav: { group: "Strategist", label: "Approvals", icon: ClipboardCheck, order: 20 } },
  { path: "strategist/log", permission: "strategist.read", load: () => import("./ActionLog"), nav: { group: "Strategist", label: "Action log", icon: History, order: 30 } },
  { path: "strategist/knowledge", permission: "strategist.read", load: () => import("./Knowledge"), nav: { group: "Strategist", label: "Knowledge base", icon: BookOpen, order: 40 } },
  { path: "strategist/evaluation", permission: "strategist.read", load: () => import("./Evaluation"), nav: { group: "Strategist", label: "Evaluation", icon: Gauge, order: 50 } },
]);
