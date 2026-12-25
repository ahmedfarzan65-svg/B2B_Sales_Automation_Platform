import { NavLink } from "react-router";

import { useMe } from "@/auth/session";
import { useWorkspace } from "@/auth/workspace";
import { cn } from "@/lib/cn";
import { ShieldCheck } from "lucide-react";
import { Brand } from "./Brand";
import { workspaceHref } from "./paths";
import { navSections } from "./registry";

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const ws = useWorkspace();
  const { data: me } = useMe();
  const link = (isActive: boolean) =>
    cn("relative flex items-center gap-2.5 rounded-control px-3 py-1.5 transition-colors [&_svg]:size-4 [&_svg]:shrink-0 [&_svg]:transition-transform hover:[&_svg]:scale-115",
      isActive ? "nav-active bg-navy-raised font-medium text-white before:absolute before:inset-y-1.5 before:left-0 before:w-0.5 before:bg-white" : "text-navy-muted hover:bg-navy-raised hover:text-white");
  return (
    <div className="on-navy flex h-full min-h-0 flex-col bg-navy text-white">
      <div className="px-5 py-4"><Brand /></div>
      <nav aria-label="Main" className="min-h-0 flex-1 overflow-y-auto px-2 pb-4">
        {navSections().map((section) => {
          const items = section.items.filter((r) => !r.permission || ws.permissions.includes(r.permission));
          if (!items.length) return null;
          return (
            <div key={section.group} className="mt-4 first:mt-0">
              <h2 className="px-3 pb-1 font-sans text-xs font-medium text-navy-muted">{section.group}</h2>
              <ul className="flex flex-col gap-px">
                {items.map((r) => (
                  <li key={r.path}>
                    <NavLink to={workspaceHref(ws.id, r.path)} onClick={onNavigate} className={({ isActive }) => link(isActive)}>
                      <r.nav.icon aria-hidden />{r.nav.label}
                    </NavLink>
                  </li>
                ))}
              </ul>
            </div>
          );
        })}
      </nav>
      {me?.is_platform_staff && (
        <NavLink to="/platform-admin" className="flex items-center gap-2.5 border-t border-navy-line px-5 py-3 text-navy-muted hover:text-white">
          <ShieldCheck className="size-4" aria-hidden />Platform admin
        </NavLink>
      )}
    </div>
  );
}
