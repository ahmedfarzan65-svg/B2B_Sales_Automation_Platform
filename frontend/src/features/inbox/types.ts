export const REPLY_CLASSES = ["interested", "meeting_request", "question", "not_interested", "out_of_office", "unsubscribe", "bounce_or_other"] as const;
export type ReplyClass = (typeof REPLY_CLASSES)[number];

export interface Thread {
  id: string;
  subject: string;
  classification: ReplyClass | null;
  confidence: number | null;
  needs_review: boolean;
  unread: boolean;
  last_message_at: string;
  snoozed_until: string | null;
  mailbox: { id: string; email: string };
  contact: { id: string; email: string; name: string } | null;
  campaign: { id: string; name: string } | null;
  assignee: { id: string; name: string } | null;
}
export interface Message {
  id: string;
  direction: "in" | "out";
  from_email: string;
  to_emails: string[];
  subject: string;
  body_text: string;
  received_at: string;
}
export interface ThreadDetail extends Thread {
  messages: Message[];
}

export const CLASS_TONE: Record<ReplyClass, "neutral" | "accent" | "success" | "warning" | "danger"> = {
  interested: "success", meeting_request: "success", question: "accent", not_interested: "warning",
  out_of_office: "neutral", unsubscribe: "danger", bounce_or_other: "neutral",
};
export const sender = (t: Thread) => t.contact?.name || t.contact?.email || "Unknown sender";
