import { Send } from "lucide-react";

import { defineRoutes } from "@/app/types";

export default defineRoutes([
  { path: "campaigns", permission: "campaigns.read", load: () => import("./CampaignList"), nav: { group: "Campaigns", label: "Campaigns", icon: Send, order: 10 } },
  { path: "campaigns/new", permission: "campaigns.write", load: () => import("./CampaignWizard") },
  { path: "campaigns/:campaignId", permission: "campaigns.read", load: () => import("./CampaignDetail") },
  { path: "campaigns/:campaignId/edit", permission: "campaigns.write", load: () => import("./CampaignWizard") },
  { path: "campaigns/:campaignId/sequence", permission: "campaigns.read", load: () => import("./SequencePage") },
  { path: "campaigns/:campaignId/review", permission: "campaigns.write", load: () => import("./ReviewPage") },
]);
