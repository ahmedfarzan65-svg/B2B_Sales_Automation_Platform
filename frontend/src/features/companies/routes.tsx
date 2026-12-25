import { Building2, SlidersHorizontal } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "companies", permission: "leads.read", load: () => import("./Companies"), nav: { group: "Prospecting", label: "Companies", icon: Building2, order: 20 } },
  { path: "companies/duplicates", permission: "leads.read", load: () => import("./CompanyDuplicates") },
  { path: "companies/:companyId", permission: "leads.read", load: () => import("./CompanyDetail") },
  { path: "settings/custom-fields", permission: "leads.read", load: () => import("./CustomFields"), nav: { group: "Settings", label: "Custom fields", icon: SlidersHorizontal, order: 30 } },
]);
