import { useEffect, useState, type ReactNode, type RefObject } from "react";

import { cn } from "@/lib/cn";

/** Shades the side of a horizontally scrolling area that still has content, so hidden columns are not missed. */
export function ScrollEdges({ target, children, pinnedRight = false }: {
  target: RefObject<HTMLElement | null>;
  children: ReactNode;
  /** A column is pinned to the right edge, so no shade is drawn over it on wider screens. */
  pinnedRight?: boolean;
}) {
  const [more, setMore] = useState({ left: false, right: false });

  useEffect(() => {
    const el = target.current;
    if (!el) return;
    const update = () => {
      const left = el.scrollLeft > 1;
      const right = el.scrollLeft + el.clientWidth < el.scrollWidth - 1;
      setMore((m) => (m.left === left && m.right === right ? m : { left, right }));
    };
    update();
    el.addEventListener("scroll", update, { passive: true });
    // Rows arriving or columns toggling change the content width, not the box.
    const resize = typeof ResizeObserver === "undefined" ? null : new ResizeObserver(update);
    resize?.observe(el);
    if (el.firstElementChild) resize?.observe(el.firstElementChild);
    return () => {
      el.removeEventListener("scroll", update);
      resize?.disconnect();
    };
  }, [target]);

  const edge = "pointer-events-none absolute inset-y-0 z-20 w-8 from-ink/15 to-transparent transition-opacity";
  return (
    <div className="relative">
      {children}
      <div aria-hidden className={cn(edge, "left-0 bg-linear-to-r", more.left ? "opacity-100" : "opacity-0")} />
      <div aria-hidden data-testid="more-right" className={cn(edge, "right-0 bg-linear-to-l", more.right ? "opacity-100" : "opacity-0", pinnedRight && "sm:hidden")} />
    </div>
  );
}
