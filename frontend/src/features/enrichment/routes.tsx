import { ChartNoAxesColumn, History, TableProperties } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "enrichment", permission: "enrichment.read", load: () => import("./Grid"), nav: { group: "Data intelligence", label: "Enrichment", icon: TableProperties, order: 10 } },
  { path: "enrichment/runs", permission: "enrichment.read", load: () => import("./Runs"), nav: { group: "Data intelligence", label: "Run history", icon: History, order: 20 } },
  { path: "enrichment/runs/:runId", permission: "enrichment.read", load: () => import("./RunDetail") },
  { path: "enrichment/quality", permission: "enrichment.read", load: () => import("./Quality"), nav: { group: "Data intelligence", label: "Data quality", icon: ChartNoAxesColumn, order: 30 } },
]);
