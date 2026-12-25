import { ChevronsUpDown, LogOut, Menu as MenuIcon, Plus, Search, UserRound, Check, SunMoon } from "lucide-react";
import { useNavigate } from "react-router";

import { useSignOut, useUser } from "@/auth/session";
import { useWorkspace } from "@/auth/workspace";
import { Badge, Button, Menu, MenuItem, MenuLabel, MenuSeparator } from "@/components/ui";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { api, wsPath } from "@/lib/api";
import { currentTheme, setTheme } from "@/lib/theme";
import { humanize } from "@/lib/format";
import { workspaceHref } from "./paths";
import { Notifications } from "./Notifications";
import { useShell } from "./ui";

function WorkspaceSwitcher() {
  const ws = useWorkspace();
  const me = useUser();
  const navigate = useNavigate();
  return (
    <Menu align="start" trigger={
      <Button variant="ghost" className="min-w-0 shrink px-2" aria-label={`Workspace: ${ws.name}. Switch workspace`}>
        <span className="truncate font-semibold" title={ws.name}>{ws.name}</span>
        <Badge className="max-sm:hidden">{humanize(ws.current_user_role)}</Badge>
        <ChevronsUpDown aria-hidden />
      </Button>
    }>
      <MenuLabel>Your workspaces</MenuLabel>
      {me.workspaces.map((w) => (
        <MenuItem key={w.id} onSelect={() => {
          // Records the server-side context; navigation does not depend on it.
          void api.post(wsPath(w.id, "switch-context")).catch(() => undefined);
          void navigate(workspaceHref(w.id));
        }}>
          <span className="min-w-0 flex-1 truncate">{w.name}</span>
          <span className="text-xs text-muted">{humanize(w.role)}</span>
          <Check className={w.id === ws.id ? "" : "invisible"} aria-label={w.id === ws.id ? "Active" : undefined} />
        </MenuItem>
      ))}
      <MenuSeparator />
      <MenuItem onSelect={() => void navigate("/onboarding")}><Plus aria-hidden />Create workspace</MenuItem>
    </Menu>
  );
}

export function TopBar() {
  const ws = useWorkspace();
  const me = useUser();
  const signOut = useSignOut();
  const navigate = useNavigate();
  const { setNavOpen, setPaletteOpen } = useShell();
  return (
    <header className="sticky top-0 z-30 flex h-14 items-center gap-1 border-b border-line bg-surface px-3 sm:gap-2 sm:px-5">
      <Button variant="ghost" size="icon" className="lg:hidden" aria-label="Open navigation" onClick={() => setNavOpen(true)}>
        <MenuIcon />
      </Button>
      <WorkspaceSwitcher />
      <div className="ml-auto flex shrink-0 items-center gap-1 sm:gap-2">
        <Button className="text-muted max-md:hidden md:w-64 md:justify-start" onClick={() => setPaletteOpen(true)}>
          <Search aria-hidden />Search
          <kbd className="ml-auto font-sans text-xs">Ctrl K</kbd>
        </Button>
        <Button variant="ghost" size="icon" className="md:hidden" aria-label="Search" onClick={() => setPaletteOpen(true)}>
          <Search />
        </Button>
        {/* On phones the workspace name needs the room, so the switch lives in the account menu. */}
        <ThemeToggle className="max-sm:hidden" />
        <Notifications />
        <Menu trigger={
          <Button variant="ghost" size="icon" aria-label="Account menu">
            <span aria-hidden className="flex size-7 items-center justify-center rounded-full bg-navy text-xs font-semibold text-white">
              {initials(me.full_name || me.email)}
            </span>
          </Button>
        }>
          <MenuLabel>
            <span className="block font-medium text-ink">{me.full_name}</span>
            <span className="block break-all">{me.email}</span>
          </MenuLabel>
          <MenuSeparator />
          <MenuItem onSelect={() => void navigate(workspaceHref(ws.id, "settings/security"))}>
            <UserRound aria-hidden />Account security
          </MenuItem>
          <MenuItem className="sm:hidden" onSelect={() => setTheme(currentTheme() === "dark" ? "light" : "dark")}>
            <SunMoon aria-hidden />Switch theme
          </MenuItem>
          <MenuItem onSelect={() => signOut.mutate()}><LogOut aria-hidden />Sign out</MenuItem>
        </Menu>
      </div>
    </header>
  );
}

const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]?.toUpperCase()).join("");
