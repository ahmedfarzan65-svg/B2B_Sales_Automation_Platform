import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Link, useNavigate, useParams } from "react-router";

import { workspaceHref } from "@/app/paths";
import { useMe, useSignOut } from "@/auth/session";
import { Button, FormError, LoadingBlock } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { humanize } from "@/lib/format";
import { AuthFrame } from "./AuthFrame";

interface Invitation {
  email: string;
  role: string;
  workspace_name: string;
  invited_by: string;
}

export default function Invite() {
  const { token = "" } = useParams();
  const me = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const signOut = useSignOut();
  const lookup = useQuery({
    queryKey: ["invitation", token],
    queryFn: () => api.get<Invitation>(`/invitations/${encodeURIComponent(token)}`),
    retry: false,
  });
  const accept = useMutation({
    mutationFn: () => api.post<{ workspace_id: string }>(`/invitations/${encodeURIComponent(token)}/accept`),
    onSuccess: async (r) => {
      await qc.invalidateQueries({ queryKey: ["me"] });
      void navigate(workspaceHref(r.workspace_id), { replace: true });
    },
  });

  if (lookup.isPending || me.isPending) return <AuthFrame title="Opening your invitation"><LoadingBlock rows={3} /></AuthFrame>;
  if (lookup.isError) {
    return (
      <AuthFrame title="Invitation unavailable" intro="Ask the person who invited you to send a new one.">
        <FormError message={errorMessage(lookup.error)} />
        <Button asChild><Link to="/login">Go to sign in</Link></Button>
      </AuthFrame>
    );
  }
  const inv = lookup.data;
  const params = `?next=${encodeURIComponent(`/invite/${token}`)}&email=${encodeURIComponent(inv.email)}`;
  const wrongAccount = me.data && me.data.email.toLowerCase() !== inv.email.toLowerCase();
  return (
    <AuthFrame title={`Join ${inv.workspace_name}`}
      intro={<>{inv.invited_by} invited <strong className="break-all text-ink">{inv.email}</strong> as {humanize(inv.role).toLowerCase()}.</>}>
      {accept.isError && <FormError message={errorMessage(accept.error)} />}
      {!me.data ? (
        <>
          <Button asChild variant="primary" size="lg"><Link to={`/login${params}`}>Sign in to accept</Link></Button>
          <Button asChild size="lg"><Link to={`/register${params}`}>Create an account</Link></Button>
        </>
      ) : wrongAccount ? (
        <>
          <FormError message={`You are signed in as ${me.data.email}. Sign out, then sign in with the invited address.`} />
          <Button onClick={() => signOut.mutate()}>Sign out</Button>
        </>
      ) : (
        <Button variant="primary" size="lg" loading={accept.isPending} onClick={() => accept.mutate()}>Accept invitation</Button>
      )}
    </AuthFrame>
  );
}
