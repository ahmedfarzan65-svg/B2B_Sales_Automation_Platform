import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm } from "react-hook-form";
import { Link } from "react-router";
import { z } from "zod";

import { Button, FormError, TextField } from "@/components/ui";
import { api } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { AuthFrame, DevLink, linkClass } from "./AuthFrame";
import { email } from "./schemas";

const schema = z.object({ email });

export default function ForgotPassword() {
  const form = useForm<z.infer<typeof schema>>({ resolver: zodResolver(schema), defaultValues: { email: "" } });
  const request = useMutation({
    mutationFn: (v: z.infer<typeof schema>) => api.post<{ dev_token?: string }>("/auth/password-reset", v),
    onError: (e) => applyApiError(form, e),
  });
  const back = <Link className={linkClass} to="/login">Back to sign in</Link>;

  if (request.isSuccess) {
    return (
      <AuthFrame title="Check your email" footer={back}
        intro="If an account uses that address, a reset link is on its way. It works for 30 minutes.">
        <DevLink path="/reset-password" token={request.data?.dev_token} label="reset the password" />
      </AuthFrame>
    );
  }
  return (
    <AuthFrame title="Reset your password" intro="We will email you a link to choose a new one." footer={back}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit((v) => request.mutate(v))}>
        <FormError message={form.formState.errors.root?.message} />
        <TextField label="Email" type="email" autoComplete="email" error={form.formState.errors.email?.message} {...form.register("email")} />
        <Button type="submit" variant="primary" size="lg" loading={request.isPending}>Send reset link</Button>
      </form>
    </AuthFrame>
  );
}
