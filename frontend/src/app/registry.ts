/** Every src/features/<name>/routes.tsx is picked up automatically. */
import { NAV_GROUPS, type FeatureRoute, type NavGroup } from "./types";

const modules = import.meta.glob<{ default: FeatureRoute[] }>("../features/*/routes.tsx", { eager: true });

export const routes: FeatureRoute[] = Object.values(modules).flatMap((m) => m.default);

export const scoped = (scope: NonNullable<FeatureRoute["scope"]>) =>
  routes.filter((r) => (r.scope ?? "workspace") === scope);

export const hasRoute = (path: string) => scoped("workspace").some((r) => r.path === path);

export interface NavSection {
  group: NavGroup;
  items: (FeatureRoute & { nav: NonNullable<FeatureRoute["nav"]> })[];
}

export function navSections(source: FeatureRoute[] = scoped("workspace")): NavSection[] {
  return NAV_GROUPS.map((group) => ({
    group,
    items: source
      .filter((r): r is NavSection["items"][number] => r.nav?.group === group)
      .sort((a, b) => (a.nav.order ?? 100) - (b.nav.order ?? 100) || a.nav.label.localeCompare(b.nav.label)),
  })).filter((s) => s.items.length > 0);
}
