import { createBrowserRouter, Navigate, type RouteObject } from "react-router";

import { useCan } from "@/auth/workspace";
import { LoadingBlock } from "@/components/ui";
import { AppIndex, RequireAuth, SessionBoundary } from "./guards";
import { scoped } from "./registry";
import { NoAccess, NotFoundScreen, RouteError } from "./RouteErrors";
import type { FeatureRoute } from "./types";

const toRoute = (r: FeatureRoute): RouteObject => ({
  ...(r.path ? { path: r.path } : { index: true }),
  errorElement: <RouteError />,
  lazy: async () => {
    const Screen = (await r.load()).default;
    const { permission } = r;
    if (!permission) return { Component: Screen };
    function Guarded() {
      return useCan(permission) ? <Screen /> : <NoAccess />;
    }
    return { Component: Guarded };
  },
});

const Loading = () => <div className="mx-auto max-w-md p-8"><LoadingBlock /></div>;

export const createRouter = () =>
  createBrowserRouter([
    {
      element: <SessionBoundary />,
      errorElement: <RouteError />,
      HydrateFallback: Loading,
      children: [
        { path: "/", element: <Navigate to="/app" replace /> },
        ...scoped("public").map(toRoute),
        {
          element: <RequireAuth />,
          children: [
            { path: "/app", element: <AppIndex /> },
            ...scoped("account").map(toRoute),
            {
              path: "/app/w/:workspaceId",
              lazy: async () => ({ Component: (await import("./WorkspaceShell")).WorkspaceShell }),
              children: [
                { index: true, element: <Navigate to="overview" replace /> },
                ...scoped("workspace").map(toRoute),
                { path: "*", element: <NotFoundScreen /> },
              ],
            },
            {
              path: "/platform-admin",
              lazy: async () => ({ Component: (await import("./PlatformShell")).PlatformShell }),
              children: scoped("platform").map(toRoute),
            },
          ],
        },
        { path: "*", element: <NotFoundScreen /> },
      ],
    },
  ]);
