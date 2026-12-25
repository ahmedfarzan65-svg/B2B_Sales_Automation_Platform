import { UsersRound } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "leads", permission: "leads.read", load: () => import("./Leads"), nav: { group: "Prospecting", label: "Leads", icon: UsersRound, order: 40 } },
  { path: "leads/:leadId", permission: "leads.read", load: () => import("./LeadDetail") },
]);
