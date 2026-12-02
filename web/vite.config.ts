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
    sourcemap: "hidden", // maps for debugging, not linked from the scripts the browser loads (ux-review S3)
    chunkSizeWarningLimit: 1500,
    // No manual chunks: the data grid comes in with the review page (a lazy import in main.tsx), not before.
  },
});
