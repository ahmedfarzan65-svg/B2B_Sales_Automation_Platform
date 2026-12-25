import { Target } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "icps", permission: "icp.read", load: () => import("./IcpList"), nav: { group: "Prospecting", label: "ICPs", icon: Target, order: 10 } },
  { path: "icps/new", permission: "icp.write", load: () => import("./IcpBuilder") },
  { path: "icps/:icpId", permission: "icp.read", load: () => import("./IcpDetail") },
]);
