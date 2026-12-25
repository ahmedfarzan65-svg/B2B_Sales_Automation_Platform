import { Contact } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "contacts", permission: "leads.read", load: () => import("./Contacts"), nav: { group: "Prospecting", label: "Contacts", icon: Contact, order: 30 } },
  { path: "contacts/duplicates", permission: "leads.read", load: () => import("./ContactDuplicates") },
  { path: "contacts/:contactId", permission: "leads.read", load: () => import("./ContactDetail") },
]);
