import { Ban, ShieldQuestion, Signal } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/channels", permission: "channels.read", load: () => import("./Channels"), nav: { group: "Settings", label: "Channels and consent", icon: Signal, order: 30 } },
  { path: "settings/suppression", permission: "compliance.read", load: () => import("./Suppression"), nav: { group: "Settings", label: "Suppression list", icon: Ban, order: 40 } },
  { path: "settings/privacy", permission: "compliance.manage", load: () => import("./Privacy"), nav: { group: "Settings", label: "Privacy requests", icon: ShieldQuestion, order: 50 } },
]);
