import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { LoaderCircle } from "lucide-react";
import { useContext, type ComponentProps } from "react";

import { denialReason, WorkspaceContext } from "@/auth/workspace";
import { cn } from "@/lib/cn";
import { Tooltip } from "./Tooltip";

export const buttonStyles = cva(
  "inline-flex shrink-0 items-center justify-center gap-2 rounded-control border font-medium transition-colors duration-150 aria-disabled:cursor-not-allowed aria-disabled:opacity-55 disabled:cursor-not-allowed disabled:opacity-55 [&_svg]:size-4",
  {
    variants: {
      variant: {
        primary: "border-accent bg-accent text-white hover:bg-accent-strong",
        secondary: "border-line-strong bg-surface text-ink hover:bg-paper",
        ghost: "border-transparent text-ink hover:bg-line/50",
        danger: "border-danger bg-danger text-white hover:bg-danger/90",
        link: "border-transparent text-accent underline underline-offset-2 hover:text-accent-strong",
      },
      size: { sm: "h-8 px-3 text-[13px]", md: "h-9 px-4", lg: "h-11 px-5", icon: "size-9" },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps extends ComponentProps<"button">, VariantProps<typeof buttonStyles> {
  asChild?: boolean;
  loading?: boolean;
  /** Permission code; the button stays visible but inert, with the reason as a tooltip. */
  permission?: string;
  /** Any other reason the action is unavailable. */
  disabledReason?: string;
}

export function Button({
  variant, size, className, asChild, loading, permission, disabledReason, disabled, children, onClick, type, ...props
}: ButtonProps) {
  const ws = useContext(WorkspaceContext);
  const denied = permission && !ws?.permissions.includes(permission)
    ? denialReason(permission, ws?.current_user_role)
    : undefined;
  const reason = denied ?? disabledReason;
  const classes = cn(buttonStyles({ variant, size }), className);

  if (asChild && !reason) return <Slot className={classes} {...props}>{children}</Slot>;

  const button = (
    <button
      type={type ?? "button"}
      className={classes}
      disabled={disabled || loading}
      aria-disabled={reason ? true : undefined}
      aria-busy={loading || undefined}
      onClick={reason ? (e) => e.preventDefault() : onClick}
      {...props}
    >
      {loading && <LoaderCircle className="animate-spin" aria-hidden />}
      {asChild ? null : children}
    </button>
  );
  return reason ? <Tooltip content={reason}>{button}</Tooltip> : button;
}
