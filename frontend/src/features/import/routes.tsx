import { Upload } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "import", permission: "leads.import", load: () => import("./ImportWizard"), nav: { group: "Prospecting", label: "Import", icon: Upload, order: 60 } },
]);
