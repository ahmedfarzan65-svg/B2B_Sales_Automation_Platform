import * as D from "@radix-ui/react-dialog";
import { X } from "lucide-react";
import { useState, type FormEvent, type ReactElement, type ReactNode } from "react";

import { errorMessage } from "@/lib/api";
import { cn } from "@/lib/cn";
import { Button } from "./Button";
import { FormError, TextField } from "./Field";

export interface OverlayProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  trigger?: ReactElement;
  title: string;
  description?: ReactNode;
  children?: ReactNode;
  footer?: ReactNode;
  className?: string;
}

function Overlay({ kind, open, onOpenChange, trigger, title, description, children, footer, className }:
  OverlayProps & { kind: "dialog" | "drawer" }) {
  return (
    <D.Root open={open} onOpenChange={onOpenChange}>
      {trigger && <D.Trigger asChild>{trigger}</D.Trigger>}
      <D.Portal>
        <D.Overlay className="anim-fade fixed inset-0 z-40 bg-navy/45" />
        <D.Content
          aria-describedby={description ? undefined : undefined}
          className={cn(
            "fixed z-50 flex flex-col bg-surface shadow-overlay",
            kind === "dialog"
              ? "anim-pop inset-x-3 top-[8vh] mx-auto max-h-[84vh] max-w-lg rounded-panel border border-line"
              : "anim-right inset-y-0 right-0 w-full max-w-xl border-l border-line",
            className,
          )}
        >
          <header className="flex items-start justify-between gap-4 border-b border-line px-5 py-4">
            <div className="min-w-0">
              <D.Title className="font-serif text-lg font-semibold">{title}</D.Title>
              {description
                ? <D.Description className="mt-1 text-muted">{description}</D.Description>
                : <D.Description className="sr-only">{title}</D.Description>}
            </div>
            <D.Close asChild>
              <Button variant="ghost" size="icon" className="-mr-2 -mt-1" aria-label="Close"><X /></Button>
            </D.Close>
          </header>
          {children && <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">{children}</div>}
          {footer && <footer className="flex flex-wrap justify-end gap-2 border-t border-line px-5 py-3">{footer}</footer>}
        </D.Content>
      </D.Portal>
    </D.Root>
  );
}

export const Dialog = (props: OverlayProps) => <Overlay kind="dialog" {...props} />;
export const Drawer = (props: OverlayProps) => <Overlay kind="drawer" {...props} />;

export interface ConfirmDialogProps {
  open?: boolean;
  onOpenChange?: (open: boolean) => void;
  trigger?: ReactElement;
  title: string;
  /** What will happen, in plain words. */
  consequence: ReactNode;
  /** Scope and cost, e.g. [["Recipients", "240"], ["Estimated cost", "$4.80"]]. */
  facts?: ReadonlyArray<readonly [string, ReactNode]>;
  confirmLabel: string;
  danger?: boolean;
  /** The user must type this exactly (workspace deletion, etc.). */
  typeToConfirm?: string;
  /** Throwing keeps the dialog open and shows the message. */
  onConfirm: () => Promise<unknown> | unknown;
}

export function ConfirmDialog({ open, onOpenChange, trigger, title, consequence, facts, confirmLabel, danger,
  typeToConfirm, onConfirm }: ConfirmDialogProps) {
  const [internal, setInternal] = useState(false);
  const [typed, setTyped] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string>();
  const isOpen = open ?? internal;
  const change = (next: boolean) => {
    if (busy) return;
    setTyped("");
    setError(undefined);
    setInternal(next);
    onOpenChange?.(next);
  };
  const blocked = typeToConfirm !== undefined && typed !== typeToConfirm;

  async function submit(e: FormEvent) {
    e.preventDefault();
    if (blocked || busy) return;
    setBusy(true);
    setError(undefined);
    try {
      await onConfirm();
      setTyped("");
      setInternal(false);
      onOpenChange?.(false);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <Dialog open={isOpen} onOpenChange={change} trigger={trigger} title={title}>
      <form onSubmit={submit} className="flex flex-col gap-4">
        <div>{consequence}</div>
        {facts && (
          <dl className="divide-y divide-line border-y border-line">
            {facts.map(([k, v]) => (
              <div key={k} className="flex justify-between gap-4 py-2">
                <dt className="text-muted">{k}</dt>
                <dd className="tabular text-right font-medium">{v}</dd>
              </div>
            ))}
          </dl>
        )}
        {typeToConfirm !== undefined && (
          <TextField label={<>Type <strong className="break-all">{typeToConfirm}</strong> to confirm</>}
            value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" />
        )}
        <FormError message={error} />
        <div className="flex flex-wrap justify-end gap-2">
          <Button onClick={() => change(false)}>Cancel</Button>
          <Button type="submit" variant={danger ? "danger" : "primary"} loading={busy} disabled={blocked}>
            {confirmLabel}
          </Button>
        </div>
      </form>
    </Dialog>
  );
}
