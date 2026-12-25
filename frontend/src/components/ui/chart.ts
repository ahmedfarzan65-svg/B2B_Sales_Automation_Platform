/** Recharts defaults so every chart reads the same. Series order: teal, navy, amber, green, red. */
export const chartColors = ["var(--color-accent)", "var(--chart-2)", "var(--color-warning)", "var(--color-success)", "var(--color-danger)"] as const;
export const chartAxis = { stroke: "var(--color-line-strong)", tick: { fill: "var(--color-muted)", fontSize: 12 }, tickLine: false } as const;
export const chartGrid = { stroke: "var(--color-line)", vertical: false } as const;
export const chartTooltip = {
  contentStyle: { background: "var(--color-surface)", border: "1px solid var(--color-line)", borderRadius: 4, fontSize: 13, color: "var(--color-ink)" },
} as const;
