import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// The dev server proxies /api to the FastAPI backend so the browser-facing
// app only uses relative URLs (works in the sandboxed preview environment).
export default defineConfig({
  plugins: [react()],
  server: {
    host: "0.0.0.0",
    // Allow the sandboxed preview host (and any local dev host) to load the app.
    allowedHosts: true,
    proxy: {
      "/api": {
        target: process.env.VITE_API_TARGET || "http://127.0.0.1:8000",
        changeOrigin: true,
      },
    },
  },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.ts"],
    css: false,
  },
});
