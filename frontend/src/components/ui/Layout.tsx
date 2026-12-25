import { Card } from "@astryxdesign/core/Card";
import { ChevronLeft } from "lucide-react";
import { useEffect, type ReactNode } from "react";
import { Link } from "react-router";

import { cn } from "@/lib/cn";

export function PageHeader({ title, description, actions, back }: {
  title: string;
  description?: ReactNode;
  actions?: ReactNode;
  back?: { to: string; label: string };
}) {
  useEffect(() => {
    document.title = `${title} · ProspectFlow`;
  }, [title]);
  return (
    <header className="mb-6 flex flex-wrap items-end justify-between gap-x-6 gap-y-3">
      <div className="min-w-0">
        {back && (
          <Link to={back.to} className="mb-1 inline-flex items-center gap-1 text-[13px] text-accent hover:underline">
            <ChevronLeft className="size-3.5" aria-hidden />{back.label}
          </Link>
        )}
        <h1 className="break-words text-[26px]">{title}</h1>
        {description && <p className="mt-1 max-w-prose text-muted">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </header>
  );
}

/** A bordered surface for one subject. Do not tile identical panels into a grid. */
export function Panel({ title, description, actions, children, className, flush }: {
  title?: string;
  description?: ReactNode;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
  /** No inner padding (tables, lists). */
  flush?: boolean;
}) {
  return (
    <Card padding={0} className={cn("min-w-0", className)}>
      <section>
      {(title || actions) && (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-5 py-3">
          <div>
            {title && <h2 className="text-[17px]">{title}</h2>}
            {description && <p className="text-[13px] text-muted">{description}</p>}
          </div>
          {actions}
        </header>
      )}
      <div className={flush ? undefined : "p-5"}>{children}</div>
      </section>
    </Card>
  );
}
