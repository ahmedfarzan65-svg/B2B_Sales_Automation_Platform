import * as T from "@radix-ui/react-toast";
import { CircleAlert, CircleCheck, Info, X } from "lucide-react";

import { Button } from "./Button";
import { useToasts } from "./toast";

const icons = {
  success: <CircleCheck className="size-4 text-success" aria-hidden />,
  danger: <CircleAlert className="size-4 text-danger" aria-hidden />,
  neutral: <Info className="size-4 text-muted" aria-hidden />,
};

export function Toaster() {
  const { items, dismiss } = useToasts();
  return (
    <T.Provider duration={6000} swipeDirection="right">
      {items.map((t) => (
        <T.Root key={t.id} onOpenChange={(open) => !open && dismiss(t.id)}
          className="anim-toast flex items-start gap-3 rounded-panel border border-line bg-surface p-3 shadow-overlay">
          <span className="mt-0.5">{icons[t.tone]}</span>
          <div className="min-w-0 flex-1">
            <T.Title className="font-medium">{t.title}</T.Title>
            {t.description && <T.Description className="break-words text-muted">{t.description}</T.Description>}
          </div>
          <T.Close asChild><Button variant="ghost" size="sm" aria-label="Dismiss"><X /></Button></T.Close>
        </T.Root>
      ))}
      <T.Viewport className="fixed bottom-3 right-3 z-70 flex w-[min(360px,calc(100vw-24px))] flex-col gap-2" />
    </T.Provider>
  );
}
