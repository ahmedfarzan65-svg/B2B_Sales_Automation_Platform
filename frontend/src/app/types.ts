import type { LucideIcon } from "lucide-react";
import type { ComponentType } from "react";

/** Sidebar groups in blueprint 5.2 order. */
export const NAV_GROUPS = [
  "Workspace", "Prospecting", "Data intelligence", "Campaigns", "Conversations", "CRM", "Insights",
  "Strategist", "Settings",
] as const;
export type NavGroup = (typeof NAV_GROUPS)[number];

export interface FeatureRoute {
  /**
   * workspace: under /app/w/:workspaceId/ (e.g. "companies/:companyId")
   * platform: under /platform-admin/ ("" is the index)
   * public | account: from the site root; account needs a signed-in user
   */
  path: string;
  load: () => Promise<{ default: ComponentType }>;
  scope?: "workspace" | "platform" | "public" | "account";
  /** Permission code from backend shared/permissions.py. */
  permission?: string;
  /** Lists the route in the sidebar (workspace and platform scopes). Path must have no params. */
  nav?: { group: NavGroup; label: string; icon: LucideIcon; order?: number };
}

export const defineRoutes = (routes: FeatureRoute[]) => routes;
