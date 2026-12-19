import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// In dev, the React app runs on Vite and proxies /api to Django on :8000.
// In production the Django service serves the built bundle, so there is no proxy
// and the frontend calls /api on its own origin (one URL, no CORS).
export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
  // `npm run preview` serves the production build locally; proxy /api so the
  // built bundle can be exercised against Django without CORS.
  preview: {
    port: 4173,
    proxy: {
      "/api": "http://127.0.0.1:8000",
    },
  },
  build: {
    outDir: "dist",
    sourcemap: false,
  },
});
