import { Moon, Palette, Sun } from "lucide-react";

import { themeModes, themes, type ThemeSlug } from "@/astryx-themes";
import { humanize } from "@/lib/format";
import { setAppearance, shownMode, useAppearance } from "@/lib/theme";
import { Button } from "./Button";
import { Menu, MenuCheckItem, MenuLabel } from "./Menu";

export function ThemeToggle({ className }: { className?: string }) {
  const { slug, mode } = useAppearance();
  const next = shownMode(slug, mode) === "dark" ? "light" : "dark";
  return (
    <span className={className}>
      <Menu trigger={<Button variant="ghost" size="icon" aria-label="Choose theme"><Palette /></Button>}>
        <MenuLabel>Theme</MenuLabel>
        {(Object.keys(themes) as ThemeSlug[]).map((name) => (
          <MenuCheckItem key={name} checked={name === slug} onCheckedChange={() => setAppearance({ slug: name })}>
            {humanize(name)}
          </MenuCheckItem>
        ))}
      </Menu>
      <Button variant="ghost" size="icon" aria-label={`Switch to ${next} mode`} disabled={Boolean(themeModes[slug])}
        onClick={(e) => {
          const box = e.currentTarget.getBoundingClientRect();
          setAppearance({ mode: next }, { x: box.left + box.width / 2, y: box.top + box.height / 2 });
        }}>
        {next === "light" ? <Sun key="sun" className="anim-rise" /> : <Moon key="moon" className="anim-rise" />}
      </Button>
    </span>
  );
}
