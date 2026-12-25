import { useQuery } from "@tanstack/react-query";
import { Link, useSearchParams } from "react-router";

import { Button, FormError, LoadingBlock } from "@/components/ui";
import { api, errorMessage } from "@/lib/api";
import { AuthFrame } from "./AuthFrame";

export default function VerifyEmail() {
  const token = useSearchParams()[0].get("token") ?? "";
  // A query, not an effect: the one-time token is consumed exactly once, even in strict mode.
  const verify = useQuery({
    queryKey: ["verify-email", token],
    queryFn: () => api.post("/auth/verify-email", { token }).then(() => true),
    enabled: Boolean(token),
    retry: false,
    staleTime: Infinity,
  });
  const signIn = <Button asChild variant="primary" size="lg"><Link to="/login">Go to sign in</Link></Button>;

  if (!token) {
    return <AuthFrame title="Link incomplete" intro="Open the full link from your verification email.">{signIn}</AuthFrame>;
  }
  if (verify.isPending) return <AuthFrame title="Verifying your email"><LoadingBlock rows={2} /></AuthFrame>;
  if (verify.isError) {
    return (
      <AuthFrame title="We could not verify this link"
        intro="Sign in with your email and password to have a new link sent.">
        <FormError message={errorMessage(verify.error)} />{signIn}
      </AuthFrame>
    );
  }
  return <AuthFrame title="Email verified" intro="Your account is ready. Sign in to continue.">{signIn}</AuthFrame>;
}
