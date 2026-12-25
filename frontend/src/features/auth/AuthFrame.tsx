import { useEffect, type ReactNode } from "react";

import { Brand } from "@/app/Brand";

const STAGES = [
  ["ICP", "Describe who you sell to"],
  ["Leads", "Build a list that fits"],
  ["Verified", "Check every address"],
  ["Contacted", "Send within your limits"],
  ["Replied", "Sort what comes back"],
  ["Deals", "Move them to close"],
] as const;

export function AuthFrame({ title, intro, children, footer }: {
  title: string;
  intro?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
}) {
  useEffect(() => {
    document.title = `${title} · ProspectFlow`;
  }, [title]);
  return (
    <div className="grid min-h-screen lg:grid-cols-[minmax(340px,5fr)_7fr]">
      <aside className="on-navy flex flex-col justify-between gap-8 bg-navy px-6 py-4 text-white lg:p-12">
        <Brand />
        <div className="hidden lg:block">
          <p className="max-w-sm font-serif text-[28px] font-semibold leading-snug">
            One line from your ideal customer to a signed deal.
          </p>
          <ol className="mt-8 flex max-w-sm flex-col">
            {STAGES.map(([name, what], i) => (
              <li key={name} className="flex gap-4 border-t border-navy-line py-3">
                <span aria-hidden className="mt-1 h-3.5 w-9 shrink-0"
                  style={{
                    background: "#3E9AA0",
                    opacity: 0.4 + i * 0.12,
                    clipPath: "polygon(0 0, 75% 0, 100% 50%, 75% 100%, 0 100%, 25% 50%)",
                    marginLeft: i * 6,
                    marginRight: (STAGES.length - 1 - i) * 6,
                  }} />
                <span><strong className="block font-semibold">{name}</strong><span className="text-navy-muted">{what}</span></span>
              </li>
            ))}
          </ol>
        </div>
        <p className="hidden text-[13px] text-navy-muted lg:block">Every send is checked against consent, suppression and caps.</p>
      </aside>
      <main className="flex items-start justify-center px-5 py-10 lg:items-center">
        <div className="w-full max-w-sm">
          <h1 className="text-[28px]">{title}</h1>
          {intro && <div className="mt-2 text-muted">{intro}</div>}
          <div className="mt-6 flex flex-col gap-4">{children}</div>
          {footer && <div className="mt-6 border-t border-line pt-4 text-muted">{footer}</div>}
        </div>
      </main>
    </div>
  );
}

/** Local development returns the token so flows work without a mail server. */
export function DevLink({ path, token, label }: { path: string; token?: string; label: string }) {
  if (!token || !import.meta.env.DEV) return null;
  return (
    <p className="rounded-control border border-dashed border-line-strong px-3 py-2 text-[13px]">
      Development only (no mail server): <a className="text-accent underline" href={`${path}?token=${encodeURIComponent(token)}`}>{label}</a>
    </p>
  );
}

export const linkClass = "text-accent underline underline-offset-2 hover:text-accent-strong";
