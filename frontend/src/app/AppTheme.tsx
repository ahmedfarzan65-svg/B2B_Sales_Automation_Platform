import { LinkProvider } from "@astryxdesign/core/Link";
import { Theme } from "@astryxdesign/core/theme";
import type { ComponentProps, ReactNode } from "react";

import { themes } from "@/astryx-themes";
import { shownMode, useAppearance } from "@/lib/theme";

/** Astryx links go through here; a plain anchor keeps them working outside the router too. */
const Anchor = ({ children, ...props }: ComponentProps<"a">) => <a {...props}>{children}</a>;

export function AppTheme({ children }: { children: ReactNode }) {
  const { slug, mode } = useAppearance();
  return (
    <Theme theme={themes[slug]} mode={shownMode(slug, mode)}>
      <LinkProvider component={Anchor}>{children}</LinkProvider>
    </Theme>
  );
}
