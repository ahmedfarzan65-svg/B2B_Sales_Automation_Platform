/** Kanban board. Cards move by drag and drop, by the Move menu, or with Alt + left/right arrow. */
import { MoveHorizontal } from "lucide-react";
import { useRef, useState } from "react";
import { Link } from "react-router";

import { useCan } from "@/auth/workspace";
import { Button, Menu, MenuItem, MenuLabel } from "@/components/ui";
import { cn } from "@/lib/cn";
import { formatDate, formatMoney } from "@/lib/format";
import type { Deal, Stage } from "./types";

export function Board({ stages, deals, href, onMove }: {
  stages: Stage[];
  deals: Deal[];
  href: (deal: Deal) => string;
  onMove: (deal: Deal, stage: Stage) => void;
}) {
  const canWrite = useCan("crm.write");
  const [over, setOver] = useState<string>();
  const [announcement, setAnnouncement] = useState("");
  const dragging = useRef<Deal | null>(null);
  const refocus = useRef<string | null>(null);

  const move = (deal: Deal, stage: Stage) => {
    if (!canWrite || stage.id === deal.stage.id) return;
    setAnnouncement(`${deal.name} moved to ${stage.name}`);
    onMove(deal, stage);
  };
  const step = (deal: Deal, by: number) => {
    const next = stages[stages.findIndex((s) => s.id === deal.stage.id) + by];
    if (next) {
      refocus.current = deal.id;
      move(deal, next);
    }
  };

  return (
    <>
      <p role="status" className="sr-only">{announcement}</p>
      {canWrite && <p className="mb-2 text-[13px] text-muted">Drag a deal to another stage, use its Move menu, or focus it and press Alt with the left or right arrow.</p>}
      <div className="min-w-0 overflow-x-auto pb-2" role="region" aria-label="Pipeline board">
        <div className="flex min-w-max items-stretch divide-x divide-line rounded-panel border border-line bg-surface">
          {stages.map((stage) => {
            const list = deals.filter((d) => d.stage.id === stage.id);
            const total = list.reduce((sum, d) => sum + Number(d.value), 0);
            return (
              <section key={stage.id} aria-label={stage.name}
                className={cn("flex w-64 flex-col", over === stage.id && "bg-accent-soft")}
                onDragOver={(e) => { if (dragging.current) { e.preventDefault(); setOver(stage.id); } }}
                onDragLeave={(e) => { if (!e.currentTarget.contains(e.relatedTarget as Node)) setOver(undefined); }}
                onDrop={(e) => {
                  e.preventDefault();
                  setOver(undefined);
                  if (dragging.current) move(dragging.current, stage);
                  dragging.current = null;
                }}>
                <header className={cn("border-b border-line px-3 py-2", stage.kind === "won" && "border-b-2 border-b-success", stage.kind === "lost" && "border-b-2 border-b-danger")}>
                  <h2 className="text-[15px]">{stage.name}</h2>
                  <p className="tabular text-[13px] text-muted">{list.length} {list.length === 1 ? "deal" : "deals"}, {formatMoney(total)}</p>
                </header>
                <ul className="flex min-h-40 flex-1 flex-col gap-2 p-2">
                  {list.map((deal) => (
                    <li key={deal.id} draggable={canWrite}
                      onDragStart={(e) => { dragging.current = deal; e.dataTransfer.setData("text/plain", deal.id); e.dataTransfer.effectAllowed = "move"; }}
                      onDragEnd={() => { dragging.current = null; setOver(undefined); }}
                      className={cn("rounded-control border border-line bg-surface p-2.5", canWrite && "cursor-grab")}>
                      <div className="flex items-start justify-between gap-2">
                        <Link to={href(deal)} draggable={false} className="min-w-0 break-words font-medium text-accent hover:underline"
                          ref={(el) => { if (el && refocus.current === deal.id) { el.focus(); refocus.current = null; } }}
                          onKeyDown={(e) => {
                            if (e.altKey && (e.key === "ArrowRight" || e.key === "ArrowLeft")) {
                              e.preventDefault();
                              step(deal, e.key === "ArrowRight" ? 1 : -1);
                            }
                          }}>
                          {deal.name}
                        </Link>
                        <Menu trigger={<Button size="icon" variant="ghost" className="-mr-1 -mt-1 size-7" permission="crm.write" aria-label={`Move ${deal.name}`}><MoveHorizontal /></Button>}>
                          <MenuLabel>Move to stage</MenuLabel>
                          {stages.map((s) => (
                            <MenuItem key={s.id} disabled={s.id === deal.stage.id} onSelect={() => move(deal, s)}>{s.name}</MenuItem>
                          ))}
                        </Menu>
                      </div>
                      <p className="line-clamp-2 break-words text-[13px] text-muted" title={deal.company.name}>{deal.company.name}</p>
                      <p className="tabular mt-1 flex justify-between gap-2 text-[13px]">
                        <span className="font-medium">{formatMoney(Number(deal.value), deal.currency)}</span>
                        <span className="text-muted">{deal.close_date ? formatDate(deal.close_date) : "No close date"}</span>
                      </p>
                    </li>
                  ))}
                </ul>
              </section>
            );
          })}
        </div>
      </div>
    </>
  );
}
