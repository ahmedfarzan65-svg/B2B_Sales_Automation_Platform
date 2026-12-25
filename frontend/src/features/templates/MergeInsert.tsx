import { Braces } from "lucide-react";

import { Button, Menu, MenuItem } from "@/components/ui";
import { MERGE_FIELDS } from "./mergeFields";

export function MergeInsert({ onInsert, disabled }: { onInsert: (token: string) => void; disabled?: boolean }) {
  return (
    <Menu trigger={<Button size="sm" disabled={disabled}><Braces />Insert field</Button>}>
      {MERGE_FIELDS.map((f) => (
        <MenuItem key={f} onSelect={() => onInsert(`{{${f}}}`)}>{f.replaceAll("_", " ")}</MenuItem>
      ))}
    </Menu>
  );
}
