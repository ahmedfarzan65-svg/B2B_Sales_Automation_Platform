import * as D from "@radix-ui/react-dialog";
import { Command } from "cmdk";
import { Search } from "lucide-react";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router";

import { useWorkspace } from "@/auth/workspace";
import { useMe, useSignOut } from "@/auth/session";
import { workspaceHref } from "./paths";
import { hasRoute, navSections } from "./registry";
import { useShell } from "./ui";

const SEARCHABLE = [["companies", "companies"], ["contacts", "contacts"], ["leads", "leads"]] as const;

const item = "flex cursor-pointer items-center gap-2.5 rounded-control px-3 py-2 data-[selected=true]:bg-accent-soft [&_svg]:size-4 [&_svg]:text-muted";
const group = "[&_[cmdk-group-heading]]:px-3 [&_[cmdk-group-heading]]:py-1.5 [&_[cmdk-group-heading]]:text-xs [&_[cmdk-group-heading]]:text-muted";

export function CommandPalette() {
  const { paletteOpen: open, setPaletteOpen: setOpen } = useShell();
  const [query, setQuery] = useState("");
  const ws = useWorkspace();
  const { data: me } = useMe();
  const signOut = useSignOut();
  const navigate = useNavigate();

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        const isOpen = useShell.getState().paletteOpen;
        // Never stack the palette on top of another dialog.
        if (isOpen || !document.querySelector('[role="dialog"]')) setOpen(!isOpen);
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [setOpen]);

  const go = (to: string) => {
    setOpen(false);
    setQuery("");
    void navigate(to);
  };
  const term = query.trim();

  return (
    <D.Root open={open} onOpenChange={setOpen}>
      <D.Portal>
        <D.Overlay className="anim-fade fixed inset-0 z-40 bg-navy/45" />
        <D.Content className="anim-pop fixed inset-x-3 top-[10vh] z-50 mx-auto max-w-xl overflow-hidden rounded-panel border border-line bg-surface shadow-overlay">
          <D.Title className="sr-only">Search and commands</D.Title>
          <D.Description className="sr-only">Type to find a screen, record or action.</D.Description>
          <Command label="Search and commands">
            <div className="flex items-center gap-2 border-b border-line px-4">
              <Search className="size-4 text-muted" aria-hidden />
              <Command.Input value={query} onValueChange={setQuery} placeholder="Find a screen, record or action"
                className="h-12 w-full min-w-0 bg-transparent focus-visible:outline-none" />
            </div>
            <Command.List className="max-h-[55vh] overflow-y-auto p-1.5">
              <Command.Empty className="px-3 py-6 text-muted">Nothing matches. Try another word.</Command.Empty>
              {term.length > 1 && (
                <Command.Group heading="Search records" className={group} forceMount>
                  {SEARCHABLE.filter(([path]) => hasRoute(path)).map(([path, label]) => (
                    <Command.Item key={path} forceMount value={`search-${path}`} className={item}
                      onSelect={() => go(`${workspaceHref(ws.id, path)}?q=${encodeURIComponent(term)}`)}>
                      <Search aria-hidden />Search {label} for “{term}”
                    </Command.Item>
                  ))}
                </Command.Group>
              )}
              {navSections().map((s) => (
                <Command.Group key={s.group} heading={s.group} className={group}>
                  {s.items.filter((r) => !r.permission || ws.permissions.includes(r.permission)).map((r) => (
                    <Command.Item key={r.path} value={`${s.group} ${r.nav.label}`} className={item}
                      onSelect={() => go(workspaceHref(ws.id, r.path))}>
                      <r.nav.icon aria-hidden />{r.nav.label}
                    </Command.Item>
                  ))}
                </Command.Group>
              ))}
              <Command.Group heading="Account and workspaces" className={group}>
                {me?.workspaces.filter((w) => w.id !== ws.id).map((w) => (
                  <Command.Item key={w.id} value={`switch to ${w.name} ${w.id}`} className={item}
                    onSelect={() => go(workspaceHref(w.id))}>Switch to {w.name}</Command.Item>
                ))}
                {hasRoute("settings/security") && (
                  <Command.Item className={item} onSelect={() => go(workspaceHref(ws.id, "settings/security"))}>
                    Account security
                  </Command.Item>
                )}
                <Command.Item className={item} onSelect={() => signOut.mutate()}>Sign out</Command.Item>
              </Command.Group>
            </Command.List>
          </Command>
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}
