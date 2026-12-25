import { Link, useRouteError } from "react-router";

import { Button, EmptyState } from "@/components/ui";

export function RouteError() {
  const error = useRouteError();
  console.error(error);
  return (
    <EmptyState title="This screen could not be shown"
      description="It may have failed to load, or the app was updated while you were using it."
      action={<Button variant="primary" onClick={() => window.location.reload()}>Reload the page</Button>} />
  );
}

export function NotFoundScreen() {
  return (
    <EmptyState title="Page not found" description="There is nothing at this address."
      action={<Button asChild variant="primary"><Link to="/app">Go to your workspace</Link></Button>} />
  );
}

export function NoAccess() {
  return (
    <EmptyState title="Your role cannot open this screen" description="Ask a workspace admin if you need access."
      action={<Button asChild><Link to="/app">Back to overview</Link></Button>} />
  );
}
