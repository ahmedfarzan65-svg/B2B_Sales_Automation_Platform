import { Handle, Position, type Node, type NodeProps } from "@xyflow/react";
import { CircleAlert, Clock, Flag, GitBranch, Link2, Mail, MessageSquare, Phone, Play, type LucideIcon } from "lucide-react";

import { cn } from "@/lib/cn";
import { NODE_LABEL, summarise } from "./graph";
import type { NodeType, SeqNode } from "./types";

export const NODE_ICON: Record<NodeType, LucideIcon> = {
  start: Play, email: Mail, wait: Clock, condition: GitBranch, sms: MessageSquare,
  linkedin_task: Link2, call_task: Phone, end: Flag,
};

/** Each step type has a flat colour, used on the icon tile and the node's left rule. */
export const NODE_STYLE: Record<NodeType, { tile: string; rail: string }> = {
  start: { tile: "bg-navy text-white", rail: "border-l-navy" },
  email: { tile: "bg-accent-soft text-accent", rail: "border-l-accent" },
  wait: { tile: "bg-paper text-muted", rail: "border-l-line-strong" },
  condition: { tile: "bg-warning-soft text-warning", rail: "border-l-warning" },
  sms: { tile: "bg-success-soft text-success", rail: "border-l-success" },
  linkedin_task: { tile: "bg-navy/10 text-navy", rail: "border-l-navy" },
  call_task: { tile: "bg-navy/10 text-navy", rail: "border-l-navy" },
  end: { tile: "bg-paper text-muted", rail: "border-l-line-strong" },
};

export type StepNode = Node<{ step: SeqNode; errors: string[] }, "step">;

const handle = "!size-2.5 !border !border-line-strong !bg-surface";

export function StepNodeView({ data: { step, errors }, selected }: NodeProps<StepNode>) {
  const Icon = NODE_ICON[step.type];
  const small = step.type === "start" || step.type === "end";
  return (
    <div className={cn("rounded-panel border border-l-[3px] bg-surface px-3 py-2.5", small ? "w-44" : "w-60",
      NODE_STYLE[step.type].rail, selected ? "border-accent outline outline-2 outline-accent/30" : "border-line",
      errors.length > 0 && "!border-danger")}>
      {step.type !== "start" && <Handle type="target" position={Position.Top} className={handle} />}
      <div className="flex items-start gap-2.5">
        <span className={cn("grid size-8 shrink-0 place-items-center rounded-control", NODE_STYLE[step.type].tile)}>
          <Icon className="size-4" aria-hidden />
        </span>
        <div className="min-w-0 flex-1">
          <p className="flex justify-between gap-2 font-medium leading-tight">
            {NODE_LABEL[step.type]}
            {!small && <span className="text-xs font-normal text-muted">{step.id}</span>}
          </p>
          <p className="truncate text-[13px] text-muted" title={summarise(step)}>{summarise(step)}</p>
        </div>
      </div>
      {errors.length > 0 && (
        <p className="mt-2 flex gap-1.5 text-xs text-danger">
          <CircleAlert className="mt-px size-3 shrink-0" aria-hidden />{errors[0]}
        </p>
      )}
      {step.type === "condition" ? (
        <>
          <Handle type="source" id="yes" position={Position.Bottom} style={{ left: "28%" }} className={handle} />
          <Handle type="source" id="no" position={Position.Bottom} style={{ left: "72%" }} className={handle} />
        </>
      ) : step.type !== "end" && <Handle type="source" id="next" position={Position.Bottom} className={handle} />}
    </div>
  );
}
