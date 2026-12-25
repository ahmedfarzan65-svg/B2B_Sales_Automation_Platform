import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation } from "@tanstack/react-query";
import { useForm, useWatch } from "react-hook-form";
import { Link, useSearchParams } from "react-router";
import { z } from "zod";

import { Button, FormError, TextField } from "@/components/ui";
import { api } from "@/lib/api";
import { applyApiError } from "@/lib/forms";
import { AuthFrame, DevLink, linkClass } from "./AuthFrame";
import { PasswordField } from "./PasswordField";
import { email, newPassword } from "./schemas";

const schema = z.object({
  full_name: z.string().trim().min(1, "Enter your name.").max(120),
  email,
  password: newPassword,
});
type Values = z.infer<typeof schema>;

export default function Register() {
  const [search] = useSearchParams();
  const next = search.get("next");
  const query = next ? `?next=${encodeURIComponent(next)}` : "";
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { full_name: "", email: search.get("email") ?? "", password: "" },
  });
  const errors = form.formState.errors;
  const password = useWatch({ control: form.control, name: "password" });
  const register = useMutation({
    mutationFn: (v: Values) => api.post<{ dev_token?: string }>("/auth/register", v),
    onError: (e) => applyApiError(form, e),
  });

  if (register.isSuccess) {
    return (
      <AuthFrame title="Check your email"
        intro={<>We sent a message to <strong className="break-all text-ink">{form.getValues("email")}</strong>. Open its link to finish setting up your account.</>}
        footer={<Link className={linkClass} to={`/login${query}`}>Back to sign in</Link>}>
        <DevLink path="/verify-email" token={register.data?.dev_token} label="verify this email" />
      </AuthFrame>
    );
  }

  return (
    <AuthFrame title="Create your account" footer={<>Already registered? <Link className={linkClass} to={`/login${query}`}>Sign in</Link></>}>
      <form noValidate className="flex flex-col gap-4" onSubmit={form.handleSubmit((v) => register.mutate(v))}>
        <FormError message={errors.root?.message} />
        <TextField label="Full name" autoComplete="name" error={errors.full_name?.message} {...form.register("full_name")} />
        <TextField label="Work email" type="email" autoComplete="email" error={errors.email?.message} {...form.register("email")} />
        <PasswordField meter autoComplete="new-password" value={password} error={errors.password?.message} {...form.register("password")} />
        <Button type="submit" variant="primary" size="lg" loading={register.isPending}>Create account</Button>
      </form>
    </AuthFrame>
  );
}
