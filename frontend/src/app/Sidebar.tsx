import { MobileNav } from "@astryxdesign/core/MobileNav";
import { SideNav, SideNavHeading, SideNavItem, SideNavSection } from "@astryxdesign/core/SideNav";
import { ShieldCheck } from "lucide-react";
import type { ComponentProps } from "react";
import { Link, useLocation } from "react-router";

import { useMe } from "@/auth/session";
import { useWorkspace } from "@/auth/workspace";
import { Brand } from "./Brand";
import { workspaceHref } from "./paths";
import { navSections } from "./registry";
import { useShell } from "./ui";

/** Lets an Astryx nav item change route without reloading the page. */
const RouterAnchor = ({ href, ...props }: ComponentProps<"a">) => <Link to={href ?? ""} {...props} />;

/** The destinations, shared by the sidebar and the phone drawer. */
export function NavSections({ onNavigate }: { onNavigate?: () => void }) {
  const ws = useWorkspace();
  const { pathname } = useLocation();
  const current = (path: string) => {
    const href = workspaceHref(ws.id, path);
    return pathname === href || pathname.startsWith(`${href}/`);
  };
  return navSections().map((section) => {
    const items = section.items.filter((r) => !r.permission || ws.permissions.includes(r.permission));
    if (!items.length) return null;
    return (
      <SideNavSection key={section.group} title={section.group}>
        {items.map((r) => (
          <SideNavItem key={r.path} as={RouterAnchor} href={workspaceHref(ws.id, r.path)} label={r.nav.label}
            icon={<r.nav.icon aria-hidden />} isSelected={current(r.path)} onClick={onNavigate} />
        ))}
      </SideNavSection>
    );
  });
}

export function SidebarNav() {
  const ws = useWorkspace();
  const { data: me } = useMe();
  return (
    <SideNav
      collapsible
      header={<SideNavHeading heading="ProspectFlow" icon={<Brand markOnly />} headingHref={workspaceHref(ws.id, "overview")} as={RouterAnchor} />}
      footer={me?.is_platform_staff ? <SideNavItem as={RouterAnchor} href="/platform-admin" label="Platform admin" icon={<ShieldCheck />} /> : undefined}>
      <NavSections />
    </SideNav>
  );
}

export function PhoneNav() {
  const { navOpen, setNavOpen } = useShell();
  return (
    <MobileNav isOpen={navOpen} onOpenChange={setNavOpen} header={<Brand />} label="Navigation">
      <NavSections onNavigate={() => setNavOpen(false)} />
    </MobileNav>
  );
}
