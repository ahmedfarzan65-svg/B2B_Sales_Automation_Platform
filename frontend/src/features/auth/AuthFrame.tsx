import { useEffect, type ReactNode } from "react";

import { Brand } from "@/app/Brand";
import { ThemeToggle } from "@/components/ui/ThemeToggle";
import { FlowScene } from "./FlowScene";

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
          <p className="anim-rise max-w-sm text-white font-serif text-[28px] font-semibold leading-snug">
            One line from your ideal customer to a signed deal.
          </p>
          <div className="mt-8"><FlowScene /></div>
        </div>
        <p className="hidden text-[13px] text-navy-muted lg:block">Every send is checked against consent, suppression and caps.</p>
      </aside>
      <main className="relative flex items-start justify-center px-5 py-10 lg:items-center">
        <ThemeToggle className="absolute right-3 top-3" />
        {/* Keyed by title so each step of a flow arrives in turn. */}
        <div key={title} className="stagger w-full max-w-sm">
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
