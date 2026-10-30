import { describe, expect, it } from "vitest";

import {
  decimalTone,
  formatAmount,
  formatDecimal,
  formatPercent,
  formatSigned,
  formatTimestamp,
  isNegativeDecimal,
  isZeroDecimal,
} from "@/lib/utils";

describe("decimal string formatting", () => {
  it("groups the integer part without converting to number", () => {
    expect(formatDecimal("1234.5")).toBe("1,234.50");
    expect(formatDecimal("1234567.891")).toBe("1,234,567.891");
    expect(formatDecimal("-17.25")).toBe("-17.25");
    expect(formatDecimal("0")).toBe("0.00");
  });

  it("respects a maximum fraction length by truncation, not float rounding", () => {
    expect(formatDecimal("0.00042", { maxFractionDigits: 4 })).toBe("0.0004");
    expect(formatDecimal("9.999", { maxFractionDigits: 2 })).toBe("9.99");
  });

  it("is honest about absent values", () => {
    expect(formatDecimal(null)).toBe("—");
    expect(formatDecimal(undefined)).toBe("—");
    expect(formatDecimal("not-a-number")).toBe("not-a-number");
  });

  it("adds an explicit sign to non-zero values only", () => {
    expect(formatSigned("42.1")).toBe("+42.10");
    expect(formatSigned("-17.25")).toBe("-17.25");
    expect(formatSigned("0.00")).toBe("0.00");
    expect(formatSigned(null)).toBe("—");
  });

  it("classifies sign and zero from the string, never from a float", () => {
    expect(isNegativeDecimal("-0.01")).toBe(true);
    expect(isNegativeDecimal("0.00")).toBe(false);
    expect(isNegativeDecimal("-0.00")).toBe(false);
    expect(isZeroDecimal("0.000")).toBe(true);
    expect(isZeroDecimal("-12")).toBe(false);
    expect(decimalTone("0.000")).toBe("neutral");
    expect(decimalTone("-2")).toBe("negative");
    expect(decimalTone("2")).toBe("positive");
  });

  it("formats amounts, percentages and timestamps consistently", () => {
    expect(formatAmount("1234.5", "USDT")).toBe("1,234.50 USDT");
    expect(formatAmount(null, "USDT")).toBe("—");
    expect(formatPercent("2.41")).toBe("2.41%");
    expect(formatPercent(null)).toBe("—");
    expect(formatTimestamp("2026-10-30T12:34:56.789Z")).toContain("2026");
    expect(formatTimestamp("2026-10-30T12:34:56.789Z")).toContain("UTC");
    expect(formatTimestamp(null)).toBe("—");
  });
});
