import { KeyRound, Sparkles } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "settings/providers", permission: "enrichment.read", load: () => import("./ProviderKeys"), nav: { group: "Settings", label: "Data providers", icon: KeyRound, order: 10 } },
  { path: "settings/ai", permission: "usage.read", load: () => import("./AiModel"), nav: { group: "Settings", label: "AI model", icon: Sparkles, order: 20 } },
]);
