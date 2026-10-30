import { clsx, type ClassValue } from "clsx";
import { twMerge } from "tailwind-merge";

export function cn(...inputs: ClassValue[]): string {
  return twMerge(clsx(inputs));
}

const DECIMAL_PATTERN = /^-?\d+(?:\.\d+)?$/;

export function isDecimalString(value: string): boolean {
  return DECIMAL_PATTERN.test(value);
}

export function isNegativeDecimal(value: string | null | undefined): boolean {
  return typeof value === "string" && value.startsWith("-") && !isZeroDecimal(value);
}

export function isZeroDecimal(value: string | null | undefined): boolean {
  if (typeof value !== "string") return false;
  return /^-?0*(?:\.0*)?$/.test(value);
}

/** Truncates (never rounds up) a fraction to `digits`, purely for display. */
function trimFraction(fraction: string, maxDigits: number, minDigits: number): string {
  if (maxDigits < 0) return fraction;
  const cut = fraction.slice(0, maxDigits);
  const padded = cut.padEnd(minDigits, "0");
  const stripped = padded.replace(/0+$/, "");
  return stripped.length < minDigits
    ? padded.slice(0, Math.max(minDigits, stripped.length))
    : stripped;
}

/**
 * Formats a decimal **string** for display without ever converting it to `number`.
 *
 * This is presentation only: it groups the integer part and trims the fraction. It does not
 * perform financial arithmetic, rounding policy, or currency conversion.
 */
export function formatDecimal(
  value: string | null | undefined,
  options: { maxFractionDigits?: number; minFractionDigits?: number } = {},
): string {
  if (value === null || value === undefined || value === "") return "—";
  if (!isDecimalString(value)) return value;

  const negative = value.startsWith("-");
  const unsigned = negative ? value.slice(1) : value;
  const [rawInteger = "0", rawFraction] = unsigned.split(".");
  const integer = rawInteger.replace(/^0+(?=\d)/, "").replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  const maxFractionDigits = options.maxFractionDigits ?? Math.max(rawFraction?.length ?? 0, 2);
  const minFractionDigits = Math.min(options.minFractionDigits ?? 2, maxFractionDigits);
  const fraction = trimFraction(rawFraction ?? "", maxFractionDigits, minFractionDigits);
  const magnitude = fraction.length > 0 ? `${integer}.${fraction}` : integer;

  if (isZeroDecimal(value)) return magnitude;
  return negative ? `-${magnitude}` : magnitude;
}

/** Formats a fiat-like amount with its asset suffix, e.g. `12,345.00 USDT`. */
export function formatAmount(
  value: string | null | undefined,
  asset: string,
  options?: { maxFractionDigits?: number },
): string {
  if (value === null || value === undefined) return "—";
  return `${formatDecimal(value, { maxFractionDigits: options?.maxFractionDigits ?? 2 })} ${asset}`;
}

/** Adds an explicit sign to a PnL-style value. The sign comes from the string itself. */
export function formatSigned(value: string | null | undefined, digits = 2): string {
  if (value === null || value === undefined || value === "") return "—";
  const formatted = formatDecimal(value, { maxFractionDigits: digits, minFractionDigits: digits });
  if (formatted === "—" || isZeroDecimal(value)) return formatted;
  return isNegativeDecimal(value) ? formatted : `+${formatted}`;
}

export function decimalTone(value: string | null | undefined): "positive" | "negative" | "neutral" {
  if (value === null || value === undefined || value === "" || isZeroDecimal(value))
    return "neutral";
  return isNegativeDecimal(value) ? "negative" : "positive";
}

/** Renders a decimal string as a percentage without arithmetic. */
export function formatPercent(value: string | null | undefined, digits = 2): string {
  if (value === null || value === undefined) return "—";
  const formatted = formatDecimal(value, { maxFractionDigits: digits, minFractionDigits: digits });
  if (formatted === "—") return "—";
  return `${formatted}%`;
}

const UTC_FORMATTER = new Intl.DateTimeFormat("en-GB", {
  timeZone: "UTC",
  year: "numeric",
  month: "short",
  day: "2-digit",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
  hour12: false,
});

export function formatTimestamp(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return `${UTC_FORMATTER.format(date)} UTC`;
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("en-GB", { timeZone: "UTC", dateStyle: "medium" }).format(date);
}

export function formatRelative(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return "—";
  const deltaSeconds = Math.round((date.getTime() - Date.now()) / 1000);
  const units: Array<[Intl.RelativeTimeFormatUnit, number]> = [
    ["year", 60 * 60 * 24 * 365],
    ["month", 60 * 60 * 24 * 30],
    ["day", 60 * 60 * 24],
    ["hour", 60 * 60],
    ["minute", 60],
    ["second", 1],
  ];
  const formatter = new Intl.RelativeTimeFormat("en", { numeric: "auto" });
  for (const [unit, seconds] of units) {
    if (Math.abs(deltaSeconds) >= seconds || unit === "second") {
      return formatter.format(Math.round(deltaSeconds / seconds), unit);
    }
  }
  return "—";
}

export function shortId(value: string | null | undefined, length = 8): string {
  if (!value) return "—";
  return value.length <= length ? value : `${value.slice(0, length)}…`;
}

export function truncate(value: string | null | undefined, length = 60): string {
  if (!value) return "—";
  return value.length <= length ? value : `${value.slice(0, length)}…`;
}

export function generateIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `idem-${Date.now()}-${Math.random().toString(36).slice(2, 12)}`;
}

export function titleCase(value: string): string {
  return value
    .toLowerCase()
    .split(/[_\s]+/)
    .map((part) => (part.length > 0 ? part[0]!.toUpperCase() + part.slice(1) : part))
    .join(" ");
}
