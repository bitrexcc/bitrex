"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { toast } from "sonner";

import { dataMode } from "@/lib/api";
import { isApiError } from "@/lib/api/errors";
import { useAuth } from "@/lib/auth/auth-context";
import { RegisterForm } from "@/features/auth/register-form";

export default function RegisterPage() {
  const router = useRouter();
  const { register, login } = useAuth();
  const [pending, setPending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  return (
    <div>
      <h1 className="text-xl font-semibold tracking-tight">Create account</h1>
      <p className="mt-1 text-sm text-muted">
        Registration creates a virtual account with a ledger-backed starting balance on the backend.
      </p>

      <div className="mt-6">
        <RegisterForm
          pending={pending}
          serverError={error}
          onSubmit={async (values) => {
            setPending(true);
            setError(null);
            try {
              await register({
                displayName: values.displayName,
                email: values.email.trim(),
                password: values.password,
              });
              // The contract returns no tokens on registration: the client signs in explicitly.
              await login({ email: values.email.trim(), password: values.password });
              toast.success("Virtual account created. Welcome to Bitrex.");
              router.replace("/dashboard");
            } catch (cause) {
              if (isApiError(cause) && cause.code === "EMAIL_ALREADY_REGISTERED") {
                setError("That email is already registered. Sign in instead.");
              } else {
                setError(
                  isApiError(cause)
                    ? cause.message
                    : "Registration failed. Check your connection and try again.",
                );
              }
            } finally {
              setPending(false);
            }
          }}
        />
      </div>

      <p className="mt-5 text-xs text-muted">
        Already registered?{" "}
        <Link href="/login" className="text-brand underline-offset-2 hover:underline">
          Sign in
        </Link>
      </p>
      <p className="mt-6 text-[0.6875rem] leading-relaxed text-faint">
        {dataMode === "mock"
          ? "Demo mode: registrations live in this browser session only and disappear on reload."
          : "By registering you accept that this is a simulated environment with virtual balances only."}
      </p>
    </div>
  );
}
