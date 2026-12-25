import { Button as AstryxButton } from "@astryxdesign/core/Button";
import { cva, type VariantProps } from "class-variance-authority";
import { Children, isValidElement, useContext, type ComponentProps, type MouseEvent, type ReactElement, type ReactNode } from "react";
import { Link, type To } from "react-router";

import { denialReason, WorkspaceContext } from "@/auth/workspace";
import { cn } from "@/lib/cn";

/** Only the text-link look is ours; every other button is the Astryx one. */
export const buttonStyles = cva(
  "inline-flex shrink-0 items-center gap-2 font-medium underline underline-offset-2 text-accent-strong aria-disabled:opacity-55 disabled:opacity-55 [&_svg]:size-4",
  { variants: { size: { sm: "h-8 text-[13px]", md: "h-9", lg: "h-11", icon: "size-9" } }, defaultVariants: { size: "md" } },
);

type Variant = "primary" | "secondary" | "ghost" | "danger" | "link";

export interface ButtonProps extends ComponentProps<"button">, Pick<VariantProps<typeof buttonStyles>, "size"> {
  variant?: Variant;
  asChild?: boolean;
  loading?: boolean;
  /** Permission code; the button stays visible but inert, with the reason as a tooltip. */
  permission?: string;
  /** Any other reason the action is unavailable. */
  disabledReason?: string;
}

/** The words inside a button, which Astryx wants as its accessible name. */
function textOf(node: ReactNode): string {
  return Children.toArray(node).map((child) => {
    if (typeof child === "string" || typeof child === "number") return String(child);
    return isValidElement<{ children?: ReactNode }>(child) ? textOf(child.props.children) : "";
  }).join("").trim();
}

const RouterAnchor = ({ href, ...props }: ComponentProps<"a">) => <Link to={href ?? ""} {...props} />;

export function Button({
  variant = "secondary", size, className, asChild, loading, permission, disabledReason, disabled, children, onClick, type, ...props
}: ButtonProps) {
  const ws = useContext(WorkspaceContext);
  const denied = permission && !ws?.permissions.includes(permission)
    ? denialReason(permission, ws?.current_user_role)
    : undefined;
  const reason = denied ?? disabledReason;
  // asChild wraps a router link: keep its destination and content, take the Astryx button look.
  const link = asChild && isValidElement(children) ? (children as ReactElement<{ to: To; children?: ReactNode }>) : null;
  const content = link ? link.props.children : children;
  const label = props["aria-label"] ?? (textOf(content) || "Button");

  if (variant === "link") {
    return (
      <button type={type ?? "button"} {...props} className={cn(buttonStyles({ size }), className)}
        disabled={disabled || loading} aria-disabled={reason ? true : undefined} title={reason}
        onClick={reason ? (e) => e.preventDefault() : onClick}>
        {content}
      </button>
    );
  }

  return (
    <AstryxButton
      {...props}
      label={label}
      type={type ?? "button"}
      variant={variant === "danger" ? "destructive" : variant}
      size={size === "icon" || !size ? "md" : size}
      isIconOnly={size === "icon"}
      isDisabled={disabled || Boolean(reason)}
      isLoading={loading}
      tooltip={reason}
      className={cn("shrink-0 [&_svg]:size-4", className)}
      onClick={reason ? (e: MouseEvent) => e.preventDefault() : onClick}
      {...(link && !reason ? { href: String(link.props.to), as: RouterAnchor } : {})}
      {...(size === "icon" ? { icon: content } : { children: <span className="inline-flex items-center gap-2">{content}</span> })}
    />
  );
}
