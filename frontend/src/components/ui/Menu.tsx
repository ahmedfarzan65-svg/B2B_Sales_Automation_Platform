import * as M from "@radix-ui/react-dropdown-menu";
import { Check } from "lucide-react";
import type { ReactElement, ReactNode } from "react";

import { cn } from "@/lib/cn";

const item =
  "flex cursor-pointer select-none items-center gap-2 rounded-control px-2.5 py-2 outline-none data-[highlighted]:bg-accent-soft data-[disabled]:cursor-default data-[disabled]:opacity-55 [&_svg]:size-4";

export function Menu({ trigger, children, align = "end", className }: {
  trigger: ReactElement;
  children: ReactNode;
  align?: "start" | "end";
  className?: string;
}) {
  return (
    <M.Root>
      <M.Trigger asChild>{trigger}</M.Trigger>
      <M.Portal>
        <M.Content align={align} sideOffset={6} collisionPadding={8}
          className={cn("anim-pop z-50 max-h-[70vh] min-w-52 max-w-[calc(100vw-16px)] overflow-y-auto rounded-panel border border-line bg-surface p-1 shadow-overlay", className)}>
          {children}
        </M.Content>
      </M.Portal>
    </M.Root>
  );
}

export function MenuItem({ className, ...props }: M.DropdownMenuItemProps) {
  return <M.Item className={cn(item, className)} {...props} />;
}
export function MenuCheckItem({ children, ...props }: M.DropdownMenuCheckboxItemProps) {
  return (
    <M.CheckboxItem className={cn(item, "pl-8 relative")} onSelect={(e) => e.preventDefault()} {...props}>
      <M.ItemIndicator className="absolute left-2"><Check /></M.ItemIndicator>
      {children}
    </M.CheckboxItem>
  );
}
export const MenuLabel = (props: M.DropdownMenuLabelProps) => (
  <M.Label className="px-2.5 py-1.5 text-[13px] text-muted" {...props} />
);
export const MenuSeparator = () => <M.Separator className="my-1 h-px bg-line" />;
