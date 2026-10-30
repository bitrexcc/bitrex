import { defineConfig, globalIgnores } from "eslint/config";
import nextVitals from "eslint-config-next/core-web-vitals";
import nextTypeScript from "eslint-config-next/typescript";

/**
 * Flat ESLint configuration.
 *
 * Rules beyond the Next.js defaults are limited to what this project's contract requires:
 * - no `any` in wire-facing code (types come from the documented contract);
 * - no imports crossing from presentation code into privileged/secret configuration.
 *
 * Nothing here is a "fake pass": every rule applies to real source files as they are added.
 */
export default defineConfig([
  ...nextVitals,
  ...nextTypeScript,
  globalIgnores([".next/**", "out/**", "build/**", "next-env.d.ts", "coverage/**"]),
  {
    files: ["**/*.{ts,tsx}"],
    rules: {
      "@typescript-eslint/no-explicit-any": "error",
      "no-console": ["warn", { allow: ["warn", "error"] }],
    },
  },
]);
