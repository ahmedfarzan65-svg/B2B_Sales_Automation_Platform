import { Button, Menu, MenuItem } from "@/components/ui";
import { useMembers, type Member } from "./queries";

/** The short handle (before the @) when no teammate shares it, otherwise the whole address. */
export function handleFor(member: Member, members: Member[]) {
  const local = (email: string) => email.split("@")[0]!.toLowerCase();
  return members.filter((m) => local(m.email) === local(member.email)).length === 1 ? member.email.split("@")[0]! : member.email;
}

export const mentionedToast = (names?: string[]) => (names?.length ? `Notified ${names.join(", ")}.` : undefined);

export function MentionMenu({ onPick }: { onPick: (token: string) => void }) {
  const members = useMembers();
  const list = members.data ?? [];
  return (
    <Menu trigger={<Button size="sm" variant="ghost" permission="crm.write">Mention someone</Button>}>
      {list.length
        ? list.map((m) => <MenuItem key={m.user_id} onSelect={() => onPick(`@${handleFor(m, list)} `)}>{m.name || m.email}</MenuItem>)
        : <MenuItem disabled>No teammates found</MenuItem>}
    </Menu>
  );
}

export const appendMention = (body: string, token: string) => (body && !/\s$/.test(body) ? `${body} ${token}` : `${body}${token}`);
