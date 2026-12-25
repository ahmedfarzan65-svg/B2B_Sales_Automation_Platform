import { zodResolver } from "@hookform/resolvers/zod";
import { useMutation, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { useForm } from "react-hook-form";
import { Link, Navigate, useNavigate, useSearchParams } from "react-router";
import { z } from "zod";

import { safeNext } from "@/app/paths";
import { meKey, useMe, type Me } from "@/auth/session";
import { Button, FormError, TextField, toast } from "@/components/ui";
import { api, errorMessage, isApiError, resetCsrf } from "@/lib/api";
import { cn } from "@/lib/cn";
import { applyApiError } from "@/lib/forms";
import { AuthFrame, DevLink, linkClass } from "./AuthFrame";
import { PasswordField } from "./PasswordField";
import { email } from "./schemas";

const schema = z.object({
  email,
  password: z.string().min(1, "Enter your password."),
  otp: z.string().trim(),
});
type Values = z.infer<typeof schema>;

export default function Login() {
  const [search] = useSearchParams();
  const next = safeNext(search.get("next"));
  const me = useMe();
  const qc = useQueryClient();
  const navigate = useNavigate();
  const [needsOtp, setNeedsOtp] = useState(false);
  const [unverified, setUnverified] = useState(false);
  const form = useForm<Values>({
    resolver: zodResolver(schema),
    defaultValues: { email: search.get("email") ?? "", password: "", otp: "" },
  });
  const errors = form.formState.errors;

  const login = useMutation({
    mutationFn: (v: Values) => api.post<Me>("/auth/login", v),
    onSuccess: (user) => {
      resetCsrf();
      qc.clear();
      qc.setQueryData(meKey, user);
      void navigate(next, { replace: true });
    },
    onError: (e) => {
      const code = isApiError(e) ? e.code : "";
      setUnverified(code === "email_unverified");
      if (code === "otp_required") {
        const first = !needsOtp;
        setNeedsOtp(true);
        // The first prompt is a step, not a failure.
        if (!first) form.setError("otp", { message: errorMessage(e) });
        return;
      }
      applyApiError(form, e);
    },
  });
  const resend = useMutation({
    mutationFn: () => api.post<{ dev_token?: string }>("/auth/resend-verification", { email: form.getValues("email") }),
    onSuccess: () => toast.success("Verification email sent", "Check your inbox."),
    onError: (e) => toast.error(errorMessage(e)),
  });

  if (me.data) return <Navigate to={next} replace />;

  return (
    <AuthFrame title={needsOtp ? "Enter your code" : "Sign in"}
      intro={needsOtp ? "Open your authenticator app and type the current 6 digit code." : undefined}
      footer={needsOtp
        ? <Button variant="link" size="sm" className="px-0" onClick={() => { setNeedsOtp(false); form.setValue("otp", ""); }}>Use a different account</Button>
        : <>New here? <Link className={linkClass} to={`/register${next !== "/app" ? `?next=${encodeURIComponent(next)}` : ""}`}>Create an account</Link></>}>
      {/* A refused attempt shakes once; keyed by the count so it can shake again. */}
      <form noValidate key={needsOtp ? "otp" : "login"} className={cn("flex flex-col gap-4", errors.root && (login.failureCount % 2 ? "anim-shake" : ""))} onSubmit={form.handleSubmit((v) => {
        form.clearErrors();
        if (needsOtp && !/^\d{6}$/.test(v.otp)) return form.setError("otp", { message: "Enter the 6 digit code." });
        login.mutate(v);
      })}>
        <FormError message={errors.root?.message} />
        {needsOtp ? (
          <TextField label="Authenticator code" inputMode="numeric" autoComplete="one-time-code" maxLength={6} autoFocus
            error={errors.otp?.message} {...form.register("otp")} />
        ) : (
          <>
            <TextField label="Email" type="email" autoComplete="username" error={errors.email?.message} {...form.register("email")} />
            <PasswordField autoComplete="current-password" error={errors.password?.message} {...form.register("password")} />
            <Link className={`${linkClass} -mt-2 self-start text-[13px]`} to="/forgot-password">Forgot your password?</Link>
          </>
        )}
        {unverified && (
          <Button onClick={() => resend.mutate()} loading={resend.isPending}>Send the verification email again</Button>
        )}
        <DevLink path="/verify-email" token={resend.data?.dev_token} label="verify this email" />
        <Button type="submit" variant="primary" size="lg" loading={login.isPending}>{needsOtp ? "Verify and sign in" : "Sign in"}</Button>
      </form>
    </AuthFrame>
  );
}
