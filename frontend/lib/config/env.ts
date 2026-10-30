/**
 * Public runtime configuration.
 *
 * Only `NEXT_PUBLIC_*` values are available here, and they are public by definition. There are no
 * secrets in the frontend.
 *
 * Data mode:
 * - `api`  — every request goes to the documented HTTP API. Failures are shown as failures.
 * - `mock` — deterministic demo fixtures from `lib/api/mock`. Never enabled implicitly in production:
 *            a production build must set both `NEXT_PUBLIC_DATA_MODE=mock` and
 *            `NEXT_PUBLIC_ALLOW_MOCK=true`, and the UI shows a permanent DEMO banner.
 *
 * Invalid configuration produces a blocking configuration-error screen; the app never silently
 * falls back to demo data.
 */

export type DataMode = "api" | "mock";

export interface AppConfig {
  dataMode: DataMode;
  apiBaseUrl: string;
  isDemo: boolean;
  environment: "development" | "production" | "test";
}

export interface ConfigResult {
  config: AppConfig | null;
  error: string | null;
}

const DEFAULT_DEV_API_BASE_URL = "http://localhost:8000/api";
const DEFAULT_PROD_API_BASE_URL = "/api";

function normalizeBaseUrl(value: string): string {
  return value.replace(/\/+$/, "");
}

let cached: ConfigResult | null = null;

export function getConfig(): ConfigResult {
  if (cached) return cached;

  const nodeEnv =
    process.env.NODE_ENV === "production"
      ? "production"
      : process.env.NODE_ENV === "test"
        ? "test"
        : "development";

  const rawMode = process.env.NEXT_PUBLIC_DATA_MODE?.trim();
  const rawAllowMock = process.env.NEXT_PUBLIC_ALLOW_MOCK?.trim();

  if (rawMode && rawMode !== "api" && rawMode !== "mock") {
    cached = {
      config: null,
      error: `Invalid NEXT_PUBLIC_DATA_MODE "${rawMode}". Expected "api" or "mock".`,
    };
    return cached;
  }

  const dataMode: DataMode =
    rawMode === "api" || rawMode === "mock" ? rawMode : nodeEnv === "production" ? "api" : "mock";

  if (nodeEnv === "production" && dataMode === "mock" && rawAllowMock !== "true") {
    cached = {
      config: null,
      error:
        "Demo data mode is disabled in production builds. Set NEXT_PUBLIC_ALLOW_MOCK=true only for an explicit demo deployment, or use NEXT_PUBLIC_DATA_MODE=api.",
    };
    return cached;
  }

  const fallbackBaseUrl =
    nodeEnv === "production" ? DEFAULT_PROD_API_BASE_URL : DEFAULT_DEV_API_BASE_URL;
  const apiBaseUrl = normalizeBaseUrl(
    process.env.NEXT_PUBLIC_API_BASE_URL?.trim() || fallbackBaseUrl,
  );

  cached = {
    config: {
      dataMode,
      apiBaseUrl,
      isDemo: dataMode === "mock",
      environment: nodeEnv,
    },
    error: null,
  };
  return cached;
}

/** Test-only: clears the memoised configuration so env changes take effect. */
export function resetConfigForTests(): void {
  cached = null;
}
