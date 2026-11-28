import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In development the API runs on :8000 (uv run uvicorn projectmodel.api.main:app --reload); Vite forwards /api to it.
// In production the API serves the built app itself (web/dist), so the paths are the same.
const api = process.env.PM_API_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy: { "/api": { target: api, changeOrigin: true }, "/fonts": { target: api } } },
  build: {
    outDir: "dist",
    sourcemap: true,
    chunkSizeWarningLimit: 1500,
    rollupOptions: {
      output: { manualChunks: (id) => (id.includes("ag-grid") ? "grid" : id.includes("react-markdown") || id.includes("remark") || id.includes("micromark") || id.includes("mdast") ? "markdown" : undefined) },
    },
  },
});
