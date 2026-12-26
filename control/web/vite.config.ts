import react from "@vitejs/plugin-react";
import { defineConfig } from "vitest/config";
import { fileURLToPath } from "node:url";

// `--mode mock` runs the app on the in-browser mock API. A normal build has no mock code in it.
export default defineConfig(({ mode }) => ({
  plugins: [react()],
  resolve: {
    alias: mode === "mock" || mode === "test" ? [] : [
      { find: /^\.\/pages$/, replacement: fileURLToPath(new URL("./src/app/pages.production.ts", import.meta.url)) },
    ],
  },
  publicDir: mode === "mock" ? "mock-public" : false,
  define: { __MOCK_API__: JSON.stringify(mode === "mock" || mode === "test") },
  server: { host: true, port: 3102, strictPort: true },
  test: {
    environment: "jsdom",
    setupFiles: ["src/test/setup.ts"],
    css: false,
    restoreMocks: true,
  },
}));
