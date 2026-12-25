import { Activity } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "deliverability", permission: "deliverability.read", load: () => import("./Deliverability"), nav: { group: "Insights", label: "Deliverability", icon: Activity, order: 20 } },
]);
