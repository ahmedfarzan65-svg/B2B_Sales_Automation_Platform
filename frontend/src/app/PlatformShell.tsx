import { ArrowLeft } from "lucide-react";
import { Link, NavLink, Outlet } from "react-router";

import { useUser } from "@/auth/session";
import { cn } from "@/lib/cn";
import { Brand } from "./Brand";
import { NoAccess } from "./RouteErrors";
import { scoped } from "./registry";

/** Separate authorisation realm for platform staff. */
export function PlatformShell() {
  const me = useUser();
  if (!me.is_platform_staff) return <NoAccess />;
  return (
    <div className="min-h-screen">
      <header className="on-navy bg-navy text-white">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-1 px-4 py-3 sm:px-6">
          <Brand />
          <span className="text-navy-muted">Platform admin</span>
          <Link to="/app" className="ml-auto inline-flex items-center gap-1.5 text-navy-muted hover:text-white">
            <ArrowLeft className="size-4" aria-hidden />Back to workspace
          </Link>
        </div>
        <nav aria-label="Platform" className="flex gap-4 overflow-x-auto px-4 sm:px-6">
          {scoped("platform").filter((r) => r.nav).map((r) => (
            <NavLink key={r.path} end to={`/platform-admin/${r.path}`}
              className={({ isActive }) => cn("shrink-0 border-b-2 py-2", isActive ? "border-white" : "border-transparent text-navy-muted")}>
              {r.nav!.label}
            </NavLink>
          ))}
        </nav>
      </header>
      <main id="content" className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6"><Outlet /></main>
    </div>
  );
}
