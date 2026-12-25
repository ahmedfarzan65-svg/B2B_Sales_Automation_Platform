import { defineRoutes } from "@/app/types";

export default defineRoutes([{ scope: "account", path: "onboarding", load: () => import("./Onboarding") }]);
