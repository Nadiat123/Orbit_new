import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// The dev server proxies /api to FastAPI, so the browser talks to one origin.
// Override the backend address with ORBIT_API (e.g. ORBIT_API=http://192.168.1.20:8000).
const api = process.env.ORBIT_API || "http://127.0.0.1:8001";

export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: { port: 5173, proxy: { "/api": api } },
  preview: { port: 4173, proxy: { "/api": api } },
  test: { environment: "node" },
});
