import { Activity, Ban, Building2, Flag, OctagonX, ShieldAlert, Siren, Wrench } from "lucide-react";

import { defineRoutes } from "@/app/types";

// The platform header lists routes in the order given here.
export default defineRoutes([
  { scope: "platform", path: "", load: () => import("./Workspaces"), nav: { group: "Workspace", label: "Workspaces", icon: Building2 } },
  { scope: "platform", path: "flags", load: () => import("./Flags"), nav: { group: "Workspace", label: "Feature flags", icon: Flag } },
  { scope: "platform", path: "health", load: () => import("./Health"), nav: { group: "Workspace", label: "Health", icon: Activity } },
  { scope: "platform", path: "jobs", load: () => import("./Jobs"), nav: { group: "Workspace", label: "Failed jobs", icon: Wrench } },
  { scope: "platform", path: "alerts", load: () => import("./Alerts"), nav: { group: "Workspace", label: "Alerts", icon: Siren } },
  { scope: "platform", path: "abuse", load: () => import("./Abuse"), nav: { group: "Workspace", label: "Abuse and blocks", icon: ShieldAlert } },
  { scope: "platform", path: "suppressions", load: () => import("./Suppressions"), nav: { group: "Workspace", label: "Global suppression", icon: Ban } },
  { scope: "platform", path: "kill-switch", load: () => import("./KillSwitch"), nav: { group: "Workspace", label: "Kill switch", icon: OctagonX } },
]);
