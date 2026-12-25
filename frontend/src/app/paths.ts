export const workspaceHref = (workspaceId: string, path = "overview") => `/app/w/${workspaceId}/${path}`;

/** Only same-origin relative paths may be used as a post-login destination. */
export function safeNext(next: string | null | undefined, fallback = "/app"): string {
  return next && next.startsWith("/") && !next.startsWith("//") && !/[\\\s]/.test(next) ? next : fallback;
}

const LAST = "pf:last-workspace";
export const rememberWorkspace = (id: string) => localStorage.setItem(LAST, id);
export const lastWorkspace = () => localStorage.getItem(LAST);
