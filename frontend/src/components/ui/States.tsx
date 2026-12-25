import { Skeleton as AstryxSkeleton } from "@astryxdesign/core/Skeleton";
import { CircleAlert } from "lucide-react";
import type { ReactNode } from "react";

import { errorMessage, isApiError } from "@/lib/api";
import { cn } from "@/lib/cn";
import { Button } from "./Button";

export function Skeleton({ className }: { className?: string }) {
  return (
    <div aria-hidden className={cn("h-4", className)}>
      <AstryxSkeleton width="100%" height="100%" />
    </div>
  );
}

export function LoadingBlock({ rows = 5, label = "Loading" }: { rows?: number; label?: string }) {
  return (
    <div role="status" aria-label={label} className="flex flex-col gap-3 py-2">
      {Array.from({ length: rows }, (_, i) => <Skeleton key={i} className={i % 2 ? "w-2/3" : "w-full"} />)}
    </div>
  );
}

export function EmptyState({ title, description, action, className }: {
  title: string;
  description?: ReactNode;
  /** Every empty state gives the next action. */
  action?: ReactNode;
  className?: string;
}) {
  return (
    <div className={cn("flex flex-col items-start gap-2 px-5 py-10", className)}>
      <h2 className="text-lg">{title}</h2>
      {description && <p className="max-w-prose text-muted">{description}</p>}
      {action && <div className="mt-2 flex flex-wrap gap-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ error, onRetry, className }: {
  error: unknown;
  onRetry?: () => void;
  className?: string;
}) {
  return (
    <div role="alert" className={cn("flex flex-col items-start gap-3 px-5 py-8", className)}>
      <p className="flex gap-2 font-medium text-danger">
        <CircleAlert className="mt-0.5 size-4 shrink-0" aria-hidden />{errorMessage(error)}
      </p>
      {isApiError(error) && error.requestId && (
        <p className="break-all text-[13px] text-muted">Reference {error.requestId}</p>
      )}
      {onRetry && <Button size="sm" onClick={onRetry}>Try again</Button>}
    </div>
  );
}
