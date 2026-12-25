import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import type { ColumnDef } from "@tanstack/react-table";
import { UserPlus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { NameCell } from "@/components/ui/NameCell";
import { useUser, type Role } from "@/auth/session";
import { useCan, useWorkspace } from "@/auth/workspace";
import {
  Badge, Button, ConfirmDialog, controlStyles, DataTable, Dialog, FormError, PageHeader, SelectField, TextField, toast, useTableState,
} from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { cn } from "@/lib/cn";
import { formatDate, humanize } from "@/lib/format";
import { applyApiError } from "@/lib/forms";
import { email } from "../auth/schemas";

interface Member {
  id: string;
  user_id: string;
  name: string;
  email: string;
  role: Role;
  joined_at: string;
}
interface Invite {
  id: string;
  email: string;
  role: Role;
  expires_at: string;
}

const ROLE_HELP: Record<Role, string> = {
  owner: "Everything, including billing and deleting the workspace",
  admin: "Manages members, settings, mailboxes and providers",
  member: "Works leads, campaigns, inbox and deals",
  viewer: "Can look, cannot change",
};

export default function Members() {
  const ws = useWorkspace();
  const me = useUser();
  const qc = useQueryClient();
  const table = useTableState();
  const canManage = useCan("members.manage");
  const key = ["ws", ws.id, "members"];
  const query = useQuery({
    queryKey: key,
    queryFn: ({ signal }) => api.get<{ members: Member[]; invitations: Invite[] }>(wsPath(ws.id, "members"), undefined, signal),
  });
  const refresh = () => qc.invalidateQueries({ queryKey: key });
  const changeRole = useMutation({
    mutationFn: ({ id, role }: { id: string; role: Role }) => api.patch(wsPath(ws.id, `members/${id}`), { role }),
    onSuccess: () => toast.success("Role changed"),
    onError: (e) => toast.error("Role not changed", errorMessage(e)),
    onSettled: () => Promise.all([refresh(), qc.invalidateQueries({ queryKey: ["ws", ws.id, "detail"] })]),
  });
  const isOwner = ws.current_user_role === "owner";
  const roles = (Object.keys(ROLE_HELP) as Role[]).filter((r) => isOwner || r !== "owner");

  const columns: ColumnDef<Member>[] = [
    { id: "name", header: "Name", enableHiding: false, cell: ({ row }) => (
      <NameCell name={row.original.name}><span className="font-medium">{row.original.name}{row.original.user_id === me.id && <span className="font-normal text-muted"> (you)</span>}</span></NameCell>
    ) },
    { accessorKey: "email", header: "Email" },
    { id: "role", header: "Role", enableHiding: false, cell: ({ row: { original: m } }) =>
      canManage && (isOwner || m.role !== "owner") ? (
        <select aria-label={`Role for ${m.name}`} value={m.role} disabled={changeRole.isPending}
          className={cn(controlStyles, "h-8 w-auto")}
          onChange={(e) => changeRole.mutate({ id: m.id, role: e.target.value as Role })}>
          {roles.map((r) => <option key={r} value={r}>{humanize(r)}</option>)}
        </select>
      ) : <Badge>{humanize(m.role)}</Badge> },
    { id: "joined", header: "Joined", cell: ({ row }) => formatDate(row.original.joined_at) },
    { id: "actions", header: () => <span className="sr-only">Actions</span>, enableHiding: false, meta: { align: "right" },
      cell: ({ row: { original: m } }) => (
        <ConfirmDialog danger title={`Remove ${m.name}?`} confirmLabel="Remove member"
          consequence={<p>{m.email} loses access to {ws.name} immediately. Their past activity stays in the audit log.</p>}
          trigger={
            <Button size="sm" variant="ghost" permission="members.manage"
              disabledReason={m.role === "owner" && !isOwner ? "Only an owner can remove an owner." : undefined}>Remove</Button>
          }
          onConfirm={async () => {
            await api.delete(wsPath(ws.id, `members/${m.id}`));
            toast.success("Member removed");
            await refresh();
          }} />
      ) },
  ];

  const invites = query.data?.invitations ?? [];
  return (
    <>
      <PageHeader title="Members" description="Who can work in this workspace, and what they may do."
        actions={<InviteDialog roles={roles} onInvited={refresh} />} />
      <DataTable label="Members" columns={columns} rows={query.data?.members} state={table} getRowId={(m) => m.id}
        loading={query.isPending} error={query.error} onRetry={() => void query.refetch()}
        empty={{ title: "No members", description: "Invite a teammate to get started." }} />

      {canManage && (
        <section className="mt-8">
          <h2 className="text-lg">Pending invitations</h2>
          {invites.length === 0 ? (
            <p className="mt-1 text-muted">No invitations are waiting. Use Invite member to add a teammate.</p>
          ) : (
            <ul className="mt-3 rounded-panel border border-line bg-surface">
              {invites.map((i) => (
                <li key={i.id} className="flex flex-wrap items-center gap-x-4 gap-y-1 border-b border-line px-4 py-2.5 last:border-0">
                  <span className="min-w-0 flex-1 basis-48 break-all font-medium">{i.email}</span>
                  <Badge>{humanize(i.role)}</Badge>
                  <span className="text-muted">Expires {formatDate(i.expires_at)}</span>
                  <ConfirmDialog title="Revoke this invitation?" confirmLabel="Revoke invitation" danger
                    consequence={<p>The link sent to {i.email} will stop working.</p>}
                    trigger={<Button size="sm" variant="ghost">Revoke</Button>}
                    onConfirm={async () => {
                      await api.delete(wsPath(ws.id, `members/invitations/${i.id}`));
                      toast.success("Invitation revoked");
                      await refresh();
                    }} />
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </>
  );
}

const schema = z.object({ email, role: z.enum(["owner", "admin", "member", "viewer"]) });
type Values = z.infer<typeof schema>;

function InviteDialog({ roles, onInvited }: { roles: Role[]; onInvited: () => unknown }) {
  const ws = useWorkspace();
  const [open, setOpen] = useState(false);
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { email: "", role: "member" } });
  const role = form.watch("role");
  const invite = useMutation({
    mutationFn: (v: Values) => api.post<{ email: string; dev_token?: string }>(wsPath(ws.id, "members/invitations"), v),
    onSuccess: (r) => {
      toast.success("Invitation sent", r.email);
      form.reset();
      void onInvited();
      if (!r.dev_token) setOpen(false);
    },
    onError: (e) => applyApiError(form, e),
  });
  const devToken = import.meta.env.DEV ? invite.data?.dev_token : undefined;
  return (
    <Dialog open={open} title="Invite a member" description="They get an email with a link that works for 5 days."
      onOpenChange={(v) => {
        setOpen(v);
        if (!v) {
          form.reset();
          invite.reset();
        }
      }}
      trigger={<Button variant="primary" permission="members.manage"><UserPlus />Invite member</Button>}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit((v) => invite.mutate(v))}>
        <FormError message={form.formState.errors.root?.message} />
        <TextField label="Email" type="email" error={form.formState.errors.email?.message} {...form.register("email")} />
        <SelectField label="Role" hint={ROLE_HELP[role]} options={roles.map((r) => ({ value: r, label: humanize(r) }))} {...form.register("role")} />
        {devToken && (
          <p className="break-all rounded-control border border-dashed border-line-strong px-3 py-2 text-[13px]">
            Development only (no mail server): {window.location.origin}/invite/{devToken}
          </p>
        )}
        <Button type="submit" variant="primary" loading={invite.isPending}>Send invitation</Button>
      </form>
    </Dialog>
  );
}
