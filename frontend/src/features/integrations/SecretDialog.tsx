/** A secret the server will never show again. */
import { useState } from "react";

import { Button, controlStyles, Dialog, toast } from "@/components/ui";
import { cn } from "@/lib/cn";

export function SecretDialog({ secret, title, onClose }: { secret: string | null; title: string; onClose: () => void }) {
  const [copied, setCopied] = useState(false);
  return (
    <Dialog open={secret !== null} title={title} description="Copy it now. It is shown only once and cannot be recovered."
      onOpenChange={(v) => { if (!v) { setCopied(false); onClose(); } }}
      footer={<Button variant="primary" onClick={() => { setCopied(false); onClose(); }}>I have stored it</Button>}>
      <div className="flex gap-2">
        <input readOnly aria-label="Secret" value={secret ?? ""} onFocus={(e) => e.target.select()} className={cn(controlStyles, "h-9 font-mono text-[13px]")} />
        <Button onClick={async () => {
          try {
            await navigator.clipboard.writeText(secret ?? "");
            setCopied(true);
          } catch {
            toast.error("Could not copy", "Select the text and copy it yourself.");
          }
        }}>{copied ? "Copied" : "Copy"}</Button>
      </div>
    </Dialog>
  );
}
