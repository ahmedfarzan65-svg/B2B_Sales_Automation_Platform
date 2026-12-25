import { useEffect, useRef, useState } from "react";

import { formatNumber } from "@/lib/format";
import { motionAllowed } from "@/lib/motion";

/** Counts from the previous value to the new one, so a change in a figure is noticed. */
export function CountUp({ value }: { value: number }) {
  const [shown, setShown] = useState(() => (motionAllowed() ? 0 : value));
  const from = useRef(shown);

  useEffect(() => {
    if (!motionAllowed()) return setShown(value);
    const start = from.current;
    const began = performance.now();
    let frame = requestAnimationFrame(function tick(now) {
      const t = Math.min((now - began) / 700, 1);
      const next = t === 1 ? value : Math.round(start + (value - start) * (1 - (1 - t) ** 3));
      from.current = next;
      setShown(next);
      if (t < 1) frame = requestAnimationFrame(tick);
    });
    return () => cancelAnimationFrame(frame);
  }, [value]);

  // Screen readers get the real figure, not the frames in between.
  return (
    <>
      <span aria-hidden>{formatNumber(shown)}</span>
      <span className="sr-only">{formatNumber(value)}</span>
    </>
  );
}
