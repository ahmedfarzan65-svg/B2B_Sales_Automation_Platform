import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";

import { Button, FormError, TextField } from "@/components/ui";
import { api } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { AuthFrame, linkClass } from "./AuthFrame";
import { newPassword } from "./schemas";

const schema = z.object({ password: newPassword, confirm: z.string() })
  .refine((v) => v.password === v.confirm, { path: ["confirm"], message: "The passwords do not match." });
type Values = z.infer<typeof schema>;

export default function ResetPassword() {
  const token = useSearchParams()[0].get("token") ?? "";
  const form = useForm<Values>({ resolver: zodResolver(schema), defaultValues: { password: "", confirm: "" } });
  const errors = form.formState.errors;
  const reset = useMutation({
    mutationFn: (v: Values) => api.post("/auth/password-reset/confirm", { token, password: v.password }),
    onError: (e) => applyApiError(form, e),
  });
  const again = <Link className={linkClass} to="/forgot-password">Request a new link</Link>;

  if (!token) return <AuthFrame title="Link incomplete" intro="Open the full link from your reset email.">{again}</AuthFrame>;
  if (reset.isSuccess) {
    return (
      <AuthFrame title="Password changed" intro="Other sessions were signed out.">
        <Button asChild variant="primary" size="lg"><Link to="/login">Go to sign in</Link></Button>
      </AuthFrame>
    );
  }
  return (
    <AuthFrame title="Choose a new password" footer={again}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit((v) => reset.mutate(v))}>
        <FormError message={errors.root?.message} />
        <TextField label="New password" type="password" autoComplete="new-password" hint="At least 10 characters." error={errors.password?.message} {...form.register("password")} />
        <TextField label="Repeat new password" type="password" autoComplete="new-password" error={errors.confirm?.message} {...form.register("confirm")} />
        <Button type="submit" variant="primary" size="lg" loading={reset.isPending}>Change password</Button>
      </form>
    </AuthFrame>
  );
}
