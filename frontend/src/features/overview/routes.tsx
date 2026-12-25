import { LayoutDashboard } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "overview", load: () => import("./Overview"), nav: { group: "Workspace", label: "Overview", icon: LayoutDashboard, order: 0 } },
]);
