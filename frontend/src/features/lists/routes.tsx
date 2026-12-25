import { ListChecks } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "lists", permission: "lists.read", load: () => import("./Lists"), nav: { group: "Prospecting", label: "Lists", icon: ListChecks, order: 50 } },
  { path: "lists/:listId", permission: "lists.read", load: () => import("./ListDetail") },
]);
