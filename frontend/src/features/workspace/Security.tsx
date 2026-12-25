import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { QRCodeSVG } from "qrcode.react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { meKey, useUser } from "@/auth/session";
import { Badge, Button, FormError, PageHeader, Panel, TextField, toast } from "@/components/ui";
import { api, errorMessage, resetCsrf } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { newPassword, otp } from "../auth/schemas";

const passwordSchema = z.object({
  current_password: z.string().min(1, "Enter your current password."),
  new_password: newPassword,
  confirm: z.string(),
}).refine((v) => v.new_password === v.confirm, { path: ["confirm"], message: "The passwords do not match." });
type PasswordValues = z.infer<typeof passwordSchema>;

function ChangePassword() {
  const form = useForm<PasswordValues>({
    resolver: zodResolver(passwordSchema),
    defaultValues: { current_password: "", new_password: "", confirm: "" },
  });
  const e = form.formState.errors;
  const change = useMutation({
    mutationFn: ({ current_password, new_password }: PasswordValues) =>
      api.post("/auth/password-change", { current_password, new_password }),
    onSuccess: () => {
      resetCsrf();
      form.reset();
      toast.success("Password changed", "Your other sessions were signed out.");
    },
    // The server reports policy failures under "password".
    onError: (err) => applyApiError(form, err),
  });
  return (
    <Panel title="Password">
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit((v) => change.mutate(v))}>
        <FormError message={e.root?.message} />
        <TextField label="Current password" type="password" autoComplete="current-password" error={e.current_password?.message} {...form.register("current_password")} />
        <TextField label="New password" type="password" autoComplete="new-password" hint="At least 10 characters." error={e.new_password?.message} {...form.register("new_password")} />
        <TextField label="Repeat new password" type="password" autoComplete="new-password" error={e.confirm?.message} {...form.register("confirm")} />
        <Button type="submit" variant="primary" className="self-start" loading={change.isPending}>Change password</Button>
      </form>
    </Panel>
  );
}

const codeSchema = z.object({ code: otp });

function CodeForm({ action, label, danger, onDone }: {
  action: "enable" | "disable";
  label: string;
  danger?: boolean;
  onDone: () => void;
}) {
  const form = useForm<z.infer<typeof codeSchema>>({ resolver: zodResolver(codeSchema), defaultValues: { code: "" } });
  const submit = useMutation({
    mutationFn: (v: z.infer<typeof codeSchema>) => api.post(`/auth/totp/${action}`, v),
    onSuccess: onDone,
    onError: (e) => applyApiError(form, e),
  });
  return (
    <form noValidate className="flex flex-col gap-3" onSubmit={form.handleSubmit((v) => submit.mutate(v))}>
      <FormError message={form.formState.errors.root?.message} />
      <TextField label="6 digit code from your app" inputMode="numeric" autoComplete="one-time-code" maxLength={6}
        error={form.formState.errors.code?.message} {...form.register("code")} />
      <Button type="submit" variant={danger ? "danger" : "primary"} className="self-start" loading={submit.isPending}>{label}</Button>
    </form>
  );
}

function TwoStep() {
  const me = useUser();
  const qc = useQueryClient();
  const setup = useMutation({
    mutationFn: () => api.post<{ secret: string; otpauth_uri: string }>("/auth/totp/setup"),
    onError: (e) => toast.error(errorMessage(e)),
  });
  const done = async (message: string) => {
    await qc.invalidateQueries({ queryKey: meKey });
    setup.reset();
    toast.success(message);
  };
  return (
    <Panel title="Two-step sign in" actions={me.totp_enabled ? <Badge tone="success">On</Badge> : <Badge>Off</Badge>}>
      {me.totp_enabled ? (
        <>
          <p className="mb-4">Signing in asks for a code from your authenticator app. Enter a current code to turn this off.</p>
          <CodeForm action="disable" label="Turn off two-step sign in" danger onDone={() => void done("Two-step sign in is off")} />
        </>
      ) : setup.data ? (
        <div className="flex flex-col gap-4">
          <p>Scan this with your authenticator app, then enter the code it shows.</p>
          <div className="self-start rounded-panel border border-line bg-white p-3">
            <QRCodeSVG value={setup.data.otpauth_uri} size={168} fgColor="#142038" title="Setup QR code" />
          </div>
          <p className="text-muted">Cannot scan? Type this key: <code className="break-all font-medium text-ink">{setup.data.secret}</code></p>
          <CodeForm action="enable" label="Turn on two-step sign in" onDone={() => void done("Two-step sign in is on")} />
        </div>
      ) : (
        <>
          <p className="mb-4">Protect your account with a code from an authenticator app in addition to your password.</p>
          <Button variant="primary" loading={setup.isPending} onClick={() => setup.mutate()}>Set up two-step sign in</Button>
        </>
      )}
    </Panel>
  );
}

export default function Security() {
  const me = useUser();
  return (
    <>
      <PageHeader title="Account security" description={`Applies to ${me.email} in every workspace.`} />
      <div className="flex max-w-xl flex-col gap-6">
        <ChangePassword />
        <TwoStep />
      </div>
    </>
  );
}
