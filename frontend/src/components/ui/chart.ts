/** Recharts defaults so every chart reads the same. Series order: teal, navy, amber, green, red. */
export const chartColors = ["#0E6A70", "#13203A", "#A86A0F", "#1D7A4C", "#B42318"] as const;
export const chartAxis = { stroke: "#C3CAD6", tick: { fill: "#5B6577", fontSize: 12 }, tickLine: false } as const;
export const chartGrid = { stroke: "#DCE1E9", vertical: false } as const;
export const chartTooltip = {
  contentStyle: { border: "1px solid #DCE1E9", borderRadius: 4, fontSize: 13, color: "#142038" },
} as const;
