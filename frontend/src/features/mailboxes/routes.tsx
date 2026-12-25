import { AtSign, Globe } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/mailboxes", permission: "mailboxes.read", load: () => import("./Mailboxes"), nav: { group: "Settings", label: "Mailboxes", icon: AtSign, order: 10 } },
  { path: "settings/domains", permission: "mailboxes.read", load: () => import("./Domains"), nav: { group: "Settings", label: "Sending domains", icon: Globe, order: 20 } },
]);
