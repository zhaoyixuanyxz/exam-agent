import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

const shared = process.env.EXAM_AGENT_SHARED === "1";

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5188,
    strictPort: true,
    // Plan A: allow Tailscale IP / Cloudflare tunnel Host headers
    ...(shared ? { host: true, allowedHosts: true } : {}),
    proxy: {
      // Long agent SSE (合订拆题常 >2min); default proxy idle can cut the stream early.
      "/api": {
        target: "http://127.0.0.1:8000",
        timeout: 0,
        proxyTimeout: 0,
      },
      "/export-files": {
        target: "http://127.0.0.1:8000",
        timeout: 0,
        proxyTimeout: 0,
      },
    },
  },
});
