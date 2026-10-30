import { z } from "zod";

import { isDecimalString } from "@/lib/utils";

/**
 * Client-side form validation. This is a UX nicety only: the backend re-validates everything and
 * remains authoritative (`docs/SECURITY.md` §4). Rules mirror the documented constraints.
 */

export const loginSchema = z.object({
  email: z.email("Enter a valid email address").max(254),
  password: z.string().min(1, "Password is required").max(128),
});

export type LoginValues = z.infer<typeof loginSchema>;

export const registerSchema = z
  .object({
    displayName: z
      .string()
      .trim()
      .min(1, "Display name is required")
      .max(64, "Use at most 64 characters"),
    email: z.email("Enter a valid email address").max(254),
    password: z
      .string()
      .min(12, "Use at least 12 characters")
      .max(128, "Use at most 128 characters"),
    confirmPassword: z.string(),
  })
  .refine((values) => values.password === values.confirmPassword, {
    path: ["confirmPassword"],
    message: "Passwords do not match",
  });

export type RegisterValues = z.infer<typeof registerSchema>;

const positiveDecimal = z
  .string()
  .trim()
  .min(1, "Required")
  .refine((value) => isDecimalString(value), "Enter a decimal number")
  .refine(
    (value) => !value.startsWith("-") && !/^0*(?:\.0*)?$/.test(value),
    "Must be greater than 0",
  );

const optionalTrigger = z
  .string()
  .trim()
  .refine((value) => value === "" || isDecimalString(value), "Enter a decimal number")
  .optional();

/**
 * Order-entry fields. Only shape/positive-number checks live here; precision, notional, margin,
 * leverage ranges and every other business rule are enforced by the backend.
 */
export const orderEntrySchema = z.object({
  side: z.enum(["BUY", "SELL"]),
  type: z.enum(["MARKET", "LIMIT", "STOP_MARKET", "TAKE_PROFIT_MARKET"]),
  quantity: positiveDecimal,
  price: optionalTrigger,
  triggerPrice: optionalTrigger,
  takeProfit: optionalTrigger,
  stopLoss: optionalTrigger,
  leverage: z
    .number({ error: "Enter leverage" })
    .int("Whole numbers only")
    .min(1, "Minimum 1×")
    .max(125, "Maximum 125×"),
});

export type OrderEntryValues = z.infer<typeof orderEntrySchema>;

export const reasonSchema = z
  .string()
  .trim()
  .min(4, "Give a reason of at least 4 characters")
  .max(500, "Use at most 500 characters");
