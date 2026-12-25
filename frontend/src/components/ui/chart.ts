/** Recharts defaults so every chart reads the same. Series order: teal, navy, amber, green, red. */
export const chartColors = ["var(--color-accent)", "var(--color-data-categorical-blue)", "var(--color-warning)", "var(--color-success)", "var(--color-error)"] as const;
export const chartAxis = { stroke: "var(--color-border-emphasized)", tick: { fill: "var(--color-text-secondary)", fontSize: 12 }, tickLine: false } as const;
export const chartGrid = { stroke: "var(--color-border)", vertical: false } as const;
export const chartTooltip = {
  contentStyle: { background: "var(--color-background-surface)", border: "1px solid var(--color-border)", borderRadius: 4, fontSize: 13, color: "var(--color-text-primary)" },
} as const;
