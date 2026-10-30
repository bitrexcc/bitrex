/**
 * Shared wire-contract types for the Bitrex API.
 *
 * Authoritative source: `docs/API.md`. This file intentionally contains **only** the generic
 * envelope types (errors and pagination) plus encoding aliases. Resource shapes (users, orders,
 * positions, fills, events, plans) are NOT hand-written here: they will be generated from the
 * backend's OpenAPI document into `types/api/` (ADR-0025) once routes exist, so there is no second,
 * drifting definition of the contract.
 *
 * Rules:
 * - Money, prices, quantities, fees and PnL are decimal **strings**. Never parse them into `number`
 *   for display formatting or arithmetic; use a decimal library.
 * - Clients branch on `error.code`, never on `error.message`.
 * - Unknown error codes are treated as a generic failure, never as success.
 */

/** RFC 3339 timestamp in UTC with an explicit `Z`, e.g. `2026-10-30T12:34:56.789Z`. */
export type IsoTimestamp = string;

/** Lowercase canonical UUID v4 string. Treat as opaque. */
export type Uuid = string;

/** Decimal string, e.g. `"1234.50000000"`. Never a JSON number, never a JS `number`. */
export type DecimalString = string;

/** Cursor-pagination metadata. `nextCursor` is null exactly when `hasMore` is false. */
export interface Pagination {
  limit: number;
  hasMore: boolean;
  nextCursor: string | null;
}

/** Envelope for every collection endpoint. */
export interface Paginated<T> {
  data: T[];
  pagination: Pagination;
}

/** Field-level validation or business-rule detail. */
export interface ApiErrorDetail {
  field?: string;
  issue: string;
}

/**
 * Error body. `code` is a stable machine-readable identifier from the documented registry;
 * `message` is safe to display and must never contain internal detail.
 */
export interface ApiErrorBody {
  code: string;
  message: string;
  details?: ApiErrorDetail[];
  requestId: string;
  timestamp: IsoTimestamp;
}

/** Envelope for every non-2xx response. */
export interface ApiErrorResponse {
  error: ApiErrorBody;
}
