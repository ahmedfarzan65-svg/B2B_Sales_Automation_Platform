import { Inbox, ListChecks } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "inbox", permission: "inbox.read", load: () => import("./Inbox"), nav: { group: "Conversations", label: "Inbox", icon: Inbox, order: 10 } },
  { path: "inbox/:threadId", permission: "inbox.read", load: () => import("./Inbox") },
  { path: "review", permission: "inbox.read", load: () => import("./Review"), nav: { group: "Conversations", label: "Review queue", icon: ListChecks, order: 20 } },
]);
