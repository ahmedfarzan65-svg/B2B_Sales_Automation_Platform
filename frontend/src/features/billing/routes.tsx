import { CreditCard } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/billing", permission: "billing.read", load: () => import("./Billing"), nav: { group: "Settings", label: "Plan and billing", icon: CreditCard, order: 80 } },
]);
