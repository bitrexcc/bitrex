import type { ApiErrorDetail, ApiErrorResponse } from "@/types/api";

/**
 * Normalised failure shape for every API interaction.
 *
 * `code` is either a documented server code (see `docs/API.md` §2.1) or one of the explicitly
 * client-side codes below. UI branches on `code`, never on `message`.
 */
export type ClientErrorCode = "NETWORK_ERROR" | "INVALID_RESPONSE" | "CONFIGURATION_ERROR";

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;
  readonly details: ApiErrorDetail[];
  readonly requestId: string | null;
  readonly timestamp: string | null;

  constructor(input: {
    status: number;
    code: string;
    message: string;
    details?: ApiErrorDetail[];
    requestId?: string | null;
    timestamp?: string | null;
  }) {
    super(input.message);
    this.name = "ApiError";
    this.status = input.status;
    this.code = input.code;
    this.details = input.details ?? [];
    this.requestId = input.requestId ?? null;
    this.timestamp = input.timestamp ?? null;
  }
}

export function isApiError(value: unknown): value is ApiError {
  return value instanceof ApiError;
}

function isErrorEnvelope(value: unknown): value is ApiErrorResponse {
  if (typeof value !== "object" || value === null) return false;
  const candidate = (value as { error?: unknown }).error;
  return typeof candidate === "object" && candidate !== null;
}

export function apiErrorFromResponse(status: number, payload: unknown): ApiError {
  if (isErrorEnvelope(payload)) {
    const body = payload.error;
    return new ApiError({
      status,
      code: typeof body.code === "string" ? body.code : "INTERNAL_ERROR",
      message: typeof body.message === "string" ? body.message : "The request failed.",
      details: Array.isArray(body.details) ? body.details : [],
      requestId: typeof body.requestId === "string" ? body.requestId : null,
      timestamp: typeof body.timestamp === "string" ? body.timestamp : null,
    });
  }

  return new ApiError({
    status,
    code: "INVALID_RESPONSE",
    message: "The server returned a response this client could not understand.",
  });
}

export function networkError(): ApiError {
  return new ApiError({
    status: 0,
    code: "NETWORK_ERROR",
    message:
      "Could not reach the Bitrex API. Check your connection and that the backend is running.",
  });
}

export function configurationError(message: string): ApiError {
  return new ApiError({ status: 0, code: "CONFIGURATION_ERROR", message });
}

/** A short, non-technical explanation for codes worth explaining in the UI. */
export function errorGuidance(error: ApiError): string | null {
  switch (error.code) {
    case "TOKEN_EXPIRED":
    case "INVALID_TOKEN":
      return "Your session expired. Sign in again.";
    case "INVALID_CREDENTIALS":
      return "Check your email and password.";
    case "ACCOUNT_BLOCKED":
      return "This account is blocked. Contact an administrator.";
    case "ADMIN_REQUIRED":
      return "This area requires the admin role, which the server enforces.";
    case "FEATURE_NOT_AVAILABLE":
      return "This capability is not enabled for your current plan.";
    case "INSUFFICIENT_MARGIN":
      return "The account does not have enough free margin for this order.";
    case "PRECISION_VIOLATION":
      return "The price or quantity does not match the instrument's precision.";
    case "BELOW_MIN_NOTIONAL":
      return "The order value is below the instrument's minimum notional.";
    case "INVALID_LEVERAGE":
      return "The requested leverage is outside the instrument's allowed range.";
    case "ORDER_NOT_CANCELABLE":
      return "This order is already in a terminal state.";
    case "POSITION_NOT_OPEN":
      return "This position is no longer open.";
    case "RATE_LIMITED":
      return "Too many requests. Wait for the retry window before trying again.";
    case "MARKET_DATA_STALE":
      return "Market data is stale, so this action is blocked until quotes recover.";
    case "MARKET_DATA_UNAVAILABLE":
      return "The market data provider is unavailable.";
    case "NETWORK_ERROR":
      return "The Bitrex API could not be reached.";
    case "INVALID_RESPONSE":
      return "The server response did not match the documented contract.";
    default:
      return null;
  }
}
