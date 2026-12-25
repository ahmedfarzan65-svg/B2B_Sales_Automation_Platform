import { Check, Eye, EyeOff } from "lucide-react";
import { useState, type ComponentProps } from "react";

import { controlStyles, Field } from "@/components/ui/Field";
import { cn } from "@/lib/cn";

/** What the server checks that can be shown while typing; it also refuses common passwords on submit. */
const RULES: ReadonlyArray<[string, (value: string) => boolean]> = [
  ["10 characters or more", (v) => v.length >= 10],
  ["Not only numbers", (v) => v.length > 0 && !/^\d+$/.test(v)],
  ["Letters mixed with numbers or symbols", (v) => /[a-z]/i.test(v) && /[^a-z]/i.test(v)],
];

export function PasswordField({ label = "Password", error, meter = false, value = "", onKeyUp, ...props }:
  { label?: string; error?: string; meter?: boolean; value?: string } & Omit<ComponentProps<"input">, "value">) {
  const [shown, setShown] = useState(false);
  const [caps, setCaps] = useState(false);
  const met = RULES.filter(([, test]) => test(value)).length;
  return (
    <Field label={label} error={error} hint={caps ? "Caps Lock is on." : meter ? "Common passwords are refused." : undefined}>
      {(aria) => (
        <>
          <div className="relative">
            <input {...aria} {...props} type={shown ? "text" : "password"} className={cn(controlStyles, "h-9 pr-10")}
              onKeyUp={(e) => {
                setCaps(e.getModifierState?.("CapsLock") ?? false);
                onKeyUp?.(e);
              }} />
            <button type="button" className="absolute inset-y-0 right-0 flex w-9 items-center justify-center text-muted hover:text-ink"
              aria-label={shown ? "Hide password" : "Show password"} aria-pressed={shown} onClick={() => setShown(!shown)}>
              {shown ? <EyeOff className="size-4" aria-hidden /> : <Eye className="size-4" aria-hidden />}
            </button>
          </div>
          {meter && (
            <div>
              <div aria-hidden className="mt-1 flex gap-1">
                {RULES.map((_, i) => (
                  <span key={i} className={cn("h-1 flex-1 rounded-full transition-colors duration-300",
                    i >= met ? "bg-line" : met === RULES.length ? "bg-success" : "bg-warning")} />
                ))}
              </div>
              <ul className="mt-2 flex flex-col gap-0.5 text-[13px]">
                {RULES.map(([text, test]) => (
                  <li key={text} className={cn("flex items-center gap-1.5 transition-colors", test(value) ? "text-success" : "text-muted")}>
                    {test(value) ? <Check key="y" className="anim-rise size-3.5" aria-label="Met:" /> : <span aria-hidden className="mx-1 size-1.5 rounded-full bg-line-strong" />}
                    {text}
                  </li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
    </Field>
  );
}
