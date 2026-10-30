import react from "@vitejs/plugin-react";
import { fileURLToPath } from "node:url";

import { defineConfig } from "vitest/config";

/**
 * Test configuration.
 *
 * `@` resolves to the frontend root, mirroring `tsconfig.json`, because Vite does not read TS path
 * aliases on its own. The React plugin supplies the JSX transform (the project tsconfig keeps
 * `jsx: "preserve"` for Next). Tests run in jsdom with Testing Library cleanup in `tests/setup.ts`.
 */
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": fileURLToPath(new URL(".", import.meta.url)),
    },
  },
  test: {
    environment: "jsdom",
    setupFiles: ["./tests/setup.ts"],
    include: ["tests/**/*.test.{ts,tsx}"],
    restoreMocks: true,
    clearMocks: true,
  },
});
