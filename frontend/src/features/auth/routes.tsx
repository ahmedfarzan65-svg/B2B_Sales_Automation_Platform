import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { scope: "public", path: "login", load: () => import("./Login") },
  { scope: "public", path: "register", load: () => import("./Register") },
  { scope: "public", path: "verify-email", load: () => import("./VerifyEmail") },
  { scope: "public", path: "forgot-password", load: () => import("./ForgotPassword") },
  { scope: "public", path: "reset-password", load: () => import("./ResetPassword") },
  { scope: "public", path: "invite/:token", load: () => import("./Invite") },
]);
