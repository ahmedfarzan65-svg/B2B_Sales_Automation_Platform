const zones = Intl.supportedValuesOf("timeZone");
export const timezoneOptions = (zones.includes("UTC") ? zones : ["UTC", ...zones]).map((z) => ({ value: z, label: z }));

export function localTimezone() {
  const z = Intl.DateTimeFormat().resolvedOptions().timeZone;
  return zones.includes(z) ? z : "UTC";
}

export const WORKSPACE_TYPES = [
  { value: "sales_team", label: "Sales team" },
  { value: "agency_client", label: "Agency client" },
  { value: "individual", label: "Just me" },
] as const;
