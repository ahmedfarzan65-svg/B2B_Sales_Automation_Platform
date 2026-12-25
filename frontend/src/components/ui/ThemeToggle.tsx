import { Moon, Sun } from "lucide-react";
import { useState } from "react";

import { currentTheme, setTheme, type Theme } from "@/lib/theme";
import { Button } from "./Button";

export function ThemeToggle({ className }: { className?: string }) {
  const [theme, set] = useState<Theme>(currentTheme);
  const next = theme === "dark" ? "light" : "dark";
  return (
    <Button variant="ghost" size="icon" className={className} aria-label={`Switch to ${next} theme`} aria-pressed={theme === "dark"}
      onClick={(e) => {
        const box = e.currentTarget.getBoundingClientRect();
        set(next);
        setTheme(next, { x: box.left + box.width / 2, y: box.top + box.height / 2 });
      }}>
      {theme === "dark" ? <Sun key="sun" className="anim-rise" /> : <Moon key="moon" className="anim-rise" />}
    </Button>
  );
}
