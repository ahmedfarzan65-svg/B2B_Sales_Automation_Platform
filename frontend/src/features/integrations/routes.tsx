import { KeyRound, Webhook } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/api-keys", permission: "integrations.manage", load: () => import("./ApiKeys"), nav: { group: "Settings", label: "API keys", icon: KeyRound, order: 60 } },
  { path: "settings/webhooks", permission: "integrations.manage", load: () => import("./Webhooks"), nav: { group: "Settings", label: "Webhooks and CRM", icon: Webhook, order: 70 } },
]);
