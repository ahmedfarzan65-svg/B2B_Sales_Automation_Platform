import * as T from "@radix-ui/react-tabs";
import type { ReactNode } from "react";

export interface TabItem {
  value: string;
  label: ReactNode;
  content: ReactNode;
}

export function Tabs({ tabs, value, onValueChange, label }: {
  tabs: TabItem[];
  value?: string;
  onValueChange?: (v: string) => void;
  label: string;
}) {
  return (
    <T.Root value={value} onValueChange={onValueChange} defaultValue={value === undefined ? tabs[0]?.value : undefined}>
      <T.List aria-label={label} className="flex gap-5 overflow-x-auto overflow-y-hidden border-b border-line">
        {tabs.map((t) => (
          <T.Trigger key={t.value} value={t.value}
            className="-mb-px shrink-0 border-b-2 border-transparent py-2 font-medium text-muted transition-colors hover:text-ink data-[state=active]:border-accent data-[state=active]:text-ink">
            {t.label}
          </T.Trigger>
        ))}
      </T.List>
      {tabs.map((t) => <T.Content key={t.value} value={t.value} className="pt-5">{t.content}</T.Content>)}
    </T.Root>
  );
}
