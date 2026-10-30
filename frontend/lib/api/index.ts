import { getConfig } from "@/lib/config/env";
import type { BitrexApi } from "./contract";
import { createHttpApi } from "./http-adapter";
import { createMockApi } from "./mock/adapter";

const { config } = getConfig();

/**
 * The application talks to exactly one adapter, chosen explicitly by configuration.
 *
 * - `api`  → HTTP adapter against `docs/API.md`; failures are surfaced, never replaced with fixtures.
 * - `mock` → deterministic demo adapter, marked DEMO everywhere and refused in production unless
 *            `NEXT_PUBLIC_ALLOW_MOCK=true` is also set.
 *
 * Invalid configuration yields the HTTP adapter, whose first request throws a configuration error;
 * `Providers` replaces the whole UI with a blocking configuration screen in that case.
 */
export const api: BitrexApi = config?.dataMode === "mock" ? createMockApi() : createHttpApi();

export const dataMode: "api" | "mock" | null = config?.dataMode ?? null;
