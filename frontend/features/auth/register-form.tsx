"use client";

import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff, Loader2 } from "lucide-react";
import { useState } from "react";
import { useForm } from "react-hook-form";

import { Button } from "@/components/ui/button";
import { Field } from "@/components/ui/field";
import { Input } from "@/components/ui/input";
import { registerSchema, type RegisterValues } from "@/features/auth/schemas";

export function RegisterForm({
  onSubmit,
  pending,
  serverError,
}: {
  onSubmit: (values: {
    displayName: string;
    email: string;
    password: string;
  }) => Promise<void> | void;
  pending: boolean;
  serverError: string | null;
}) {
  const [showPassword, setShowPassword] = useState(false);
  const {
    register,
    handleSubmit,
    formState: { errors },
  } = useForm<RegisterValues>({
    resolver: zodResolver(registerSchema),
    defaultValues: { displayName: "", email: "", password: "", confirmPassword: "" },
  });

  return (
    <form
      className="space-y-4"
      noValidate
      onSubmit={handleSubmit(async (values) => {
        await onSubmit({
          displayName: values.displayName,
          email: values.email,
          password: values.password,
        });
      })}
    >
      {serverError ? (
        <div
          role="alert"
          className="rounded-md border border-negative/30 bg-negative/10 px-3 py-2 text-xs text-negative"
        >
          {serverError}
        </div>
      ) : null}

      <Field label="Display name" htmlFor="register-name" error={errors.displayName?.message}>
        <Input
          id="register-name"
          autoComplete="nickname"
          placeholder="Trader One"
          aria-invalid={Boolean(errors.displayName)}
          {...register("displayName")}
        />
      </Field>

      <Field label="Email" htmlFor="register-email" error={errors.email?.message}>
        <Input
          id="register-email"
          type="email"
          autoComplete="email"
          placeholder="trader@example.com"
          aria-invalid={Boolean(errors.email)}
          {...register("email")}
        />
      </Field>

      <Field
        label="Password"
        htmlFor="register-password"
        hint="At least 12 characters. No composition rules."
        error={errors.password?.message}
      >
        <div className="relative">
          <Input
            id="register-password"
            type={showPassword ? "text" : "password"}
            autoComplete="new-password"
            className="pr-9"
            aria-invalid={Boolean(errors.password)}
            {...register("password")}
          />
          <button
            type="button"
            onClick={() => setShowPassword((value) => !value)}
            className="absolute right-1.5 top-1.5 rounded p-1 text-faint transition-colors hover:text-foreground"
            aria-label={showPassword ? "Hide password" : "Show password"}
            aria-pressed={showPassword}
          >
            {showPassword ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
          </button>
        </div>
      </Field>

      <Field
        label="Confirm password"
        htmlFor="register-confirm"
        error={errors.confirmPassword?.message}
      >
        <Input
          id="register-confirm"
          type={showPassword ? "text" : "password"}
          autoComplete="new-password"
          aria-invalid={Boolean(errors.confirmPassword)}
          {...register("confirmPassword")}
        />
      </Field>

      <Button type="submit" size="lg" className="w-full" disabled={pending}>
        {pending ? <Loader2 className="h-4 w-4 animate-spin" aria-hidden /> : null}
        {pending ? "Creating account…" : "Create account"}
      </Button>
    </form>
  );
}
