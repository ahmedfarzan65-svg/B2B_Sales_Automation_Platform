import { ChartNoAxesCombined, LayoutGrid } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "analytics", permission: "analytics.read", load: () => import("./Analytics"), nav: { group: "Insights", label: "Analytics", icon: ChartNoAxesCombined, order: 10 } },
  { path: "analytics/dashboard", permission: "analytics.read", load: () => import("./Dashboard"), nav: { group: "Insights", label: "My dashboard", icon: LayoutGrid, order: 20 } },
]);
