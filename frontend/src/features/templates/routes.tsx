import { FileText } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "templates", permission: "campaigns.read", load: () => import("./TemplateList"), nav: { group: "Campaigns", label: "Templates", icon: FileText, order: 20 } },
  { path: "templates/new", permission: "campaigns.write", load: () => import("./TemplateEditor") },
  { path: "templates/:templateId", permission: "campaigns.read", load: () => import("./TemplateEditor") },
]);
