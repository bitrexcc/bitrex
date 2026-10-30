import { defineConfig } from "vitest/config";

/**
 * Test configuration for the frontend workspace.
 *
 * There are no tests yet, so `npm run test` fails with "no test files found" by design. Do not add
 * `passWithNoTests` or a placeholder test: the first real test accompanies the first real component
 * or API client.
 */
export default defineConfig({
  test: {
    environment: "jsdom",
    include: ["tests/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    clearMocks: true,
  },
});
