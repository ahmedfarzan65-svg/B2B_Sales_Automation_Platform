import { LoaderCircle } from "lucide-react";
import { useEffect, useState } from "react";

import type { Job } from "./model";

/** Live status of a generation job; says so plainly when nothing has picked it up. */
export function JobStatus({ status, since }: { status: Job["status"]; since?: string }) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 5000);
    return () => clearInterval(t);
  }, []);
  const slow = status === "queued" && since !== undefined && now - new Date(since).getTime() > 30_000;
  return (
    <div role="status" className="flex flex-col gap-1">
      <p className="flex items-center gap-2 font-medium">
        <LoaderCircle className="size-4 animate-spin text-accent" aria-hidden />
        {status === "queued" ? "Waiting to start" : "Reading your sources and drafting the profile"}
      </p>
      <p className="text-[13px] text-muted">
        {slow
          ? "This is taking longer than usual. The background worker may be offline; the job stays queued and you can return later."
          : "This usually takes under a minute. You can leave this page and come back."}
      </p>
    </div>
  );
}
