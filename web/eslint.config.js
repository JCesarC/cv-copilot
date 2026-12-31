import js from "@eslint/js";
import { defineConfig, globalIgnores } from "eslint/config";
import reactHooks from "eslint-plugin-react-hooks";
import tseslint from "typescript-eslint";

// In M3 the site sends nothing and stores nothing (docs/spec.md, section 8).
const message = "The site sends nothing and stores nothing in M3.";

export default defineConfig(
  globalIgnores(["dist/"]),
  js.configs.recommended,
  tseslint.configs.recommended,
  reactHooks.configs.flat.recommended,
  {
    // The rule only follows window.fetch and the like when these names are declared.
    languageOptions: { globals: { window: "readonly", self: "readonly" } },
    rules: {
      "no-restricted-globals": [
        "error",
        {
          globals: ["fetch", "XMLHttpRequest", "localStorage", "sessionStorage"].map((name) => ({
            name,
            message,
          })),
          checkGlobalObject: true,
        },
      ],
      // Without an object, so that window.document.cookie is found too.
      "no-restricted-properties": ["error", { property: "cookie", message }],
    },
  },
);
