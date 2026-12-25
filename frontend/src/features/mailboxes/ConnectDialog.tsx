import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { Plus } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { useWorkspace } from "@/auth/workspace";
import { Button, Dialog, FormError, Tabs, TextField, toast } from "@/components/ui";
import { api, errorMessage, wsPath } from "@/lib/api";
import { applyApiError } from "@/lib/forms";

const email = z.email("Enter a valid email address.");
const port = z.number("Enter a port number.").int().min(1).max(65535);
const sandboxSchema = z.object({ email, sender_name: z.string().max(120) });
const smtpSchema = sandboxSchema.extend({
  host: z.string().min(1, "Enter the SMTP server."), port, username: z.string(),
  password: z.string().min(1, "Enter the password or app password."), imap_host: z.string(), imap_port: port,
});

export function ConnectDialog({ onConnected }: { onConnected: () => unknown }) {
  const [open, setOpen] = useState(false);
  const done = async () => {
    toast.success("Mailbox connected");
    setOpen(false);
    await onConnected();
  };
  return (
    <Dialog open={open} onOpenChange={setOpen} title="Connect a mailbox" description="Campaigns send from and receive into this address."
      trigger={<Button variant="primary" permission="mailboxes.manage"><Plus />Connect mailbox</Button>}>
      <Tabs label="Connection type" tabs={[
        { value: "oauth", label: "Google or Microsoft", content: <OAuth /> },
        { value: "smtp", label: "SMTP and IMAP", content: <Smtp onDone={done} /> },
        { value: "sandbox", label: "Sandbox", content: <Sandbox onDone={done} /> },
      ]} />
    </Dialog>
  );
}

function OAuth() {
  const ws = useWorkspace();
  const start = useMutation({
    mutationFn: (provider: string) => api.post<{ authorization_url: string }>(wsPath(ws.id, `mailboxes/oauth/${provider}/start`), {}),
    onSuccess: ({ authorization_url }) => {
      // Only ever leave the app for an https sign-in page.
      if (authorization_url.startsWith("https://")) window.location.assign(authorization_url);
    },
  });
  return (
    <div className="flex flex-col gap-3">
      <p className="text-muted">You sign in on the provider's page. ProspectFlow asks to send mail and read replies, and never sees your password.</p>
      <FormError message={start.error ? errorMessage(start.error) : undefined} />
      <Button loading={start.isPending && start.variables === "google"} onClick={() => start.mutate("google")}>Continue with Google</Button>
      <Button loading={start.isPending && start.variables === "microsoft"} onClick={() => start.mutate("microsoft")}>Continue with Microsoft</Button>
    </div>
  );
}

function Smtp({ onDone }: { onDone: () => unknown }) {
  const ws = useWorkspace();
  const form = useForm<z.infer<typeof smtpSchema>>({
    resolver: zodResolver(smtpSchema),
    defaultValues: { email: "", sender_name: "", host: "", port: 587, username: "", password: "", imap_host: "", imap_port: 993 },
  });
  const [busy, setBusy] = useState(false);
  // The password is sent straight from the form and never kept in the query cache.
  const submit = form.handleSubmit(async (v) => {
    setBusy(true);
    try {
      await api.post(wsPath(ws.id, "mailboxes/smtp"), v);
      form.reset();
      await onDone();
    } catch (e) {
      applyApiError(form, e);
    } finally {
      setBusy(false);
    }
  });
  const e = form.formState.errors;
  return (
    <form noValidate className="flex flex-col gap-3" onSubmit={submit}>
      <FormError message={e.root?.message} />
      <TextField label="Email address" type="email" error={e.email?.message} {...form.register("email")} />
      <TextField label="Sender name" error={e.sender_name?.message} {...form.register("sender_name")} />
      <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-3">
        <TextField label="SMTP server" error={e.host?.message} {...form.register("host")} />
        <TextField label="Port" type="number" hint="25, 465, 587, 2525" error={e.port?.message} {...form.register("port", { valueAsNumber: true })} />
      </div>
      <TextField label="Username (optional)" hint="Defaults to the email address." autoComplete="off" {...form.register("username")} />
      <TextField label="Password" type="password" autoComplete="new-password" error={e.password?.message} {...form.register("password")} />
      <div className="grid grid-cols-[minmax(0,1fr)_6rem] gap-3">
        <TextField label="IMAP server (for replies)" error={e.imap_host?.message} {...form.register("imap_host")} />
        <TextField label="Port" type="number" error={e.imap_port?.message} {...form.register("imap_port", { valueAsNumber: true })} />
      </div>
      <Button type="submit" variant="primary" loading={busy}>Connect</Button>
    </form>
  );
}

function Sandbox({ onDone }: { onDone: () => unknown }) {
  const ws = useWorkspace();
  const form = useForm<z.infer<typeof sandboxSchema>>({ resolver: zodResolver(sandboxSchema), defaultValues: { email: "", sender_name: "" } });
  const save = useMutation({
    mutationFn: (v: z.infer<typeof sandboxSchema>) => api.post(wsPath(ws.id, "mailboxes/sandbox"), v),
    onSuccess: onDone,
    onError: (e) => applyApiError(form, e),
  });
  const e = form.formState.errors;
  return (
    <form noValidate className="flex flex-col gap-3" onSubmit={form.handleSubmit((v) => save.mutate(v))}>
      <p className="text-muted">A practice mailbox. Messages are recorded but never delivered to anyone.</p>
      <FormError message={e.root?.message} />
      <TextField label="Email address" type="email" error={e.email?.message} {...form.register("email")} />
      <TextField label="Sender name" error={e.sender_name?.message} {...form.register("sender_name")} />
      <Button type="submit" variant="primary" loading={save.isPending}>Create sandbox mailbox</Button>
    </form>
  );
}
