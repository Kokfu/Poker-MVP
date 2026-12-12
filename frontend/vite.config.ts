import { defineConfig } from 'vite'; import react from '@vitejs/plugin-react';
import { pokerWebApp } from './pwa-build.mjs';
// Preserve Host. Mark LAN peers even if they send a forged loopback Host.
// Compose publishes only on loopback and shares the backend's network namespace.
export default defineConfig({
  plugins: [react(), pokerWebApp()],
  server: {
    proxy: {
      "/api": {
        target: process.env.API_PROXY ?? "http://backend:8000",
        configure(proxy) {
          proxy.on("proxyReq", (outgoing, incoming) => {
            const peer = incoming.socket.remoteAddress;
            if (process.env.COACH_COMPOSE_LOCAL !== "1" &&
                !["127.0.0.1", "::1", "::ffff:127.0.0.1"].includes(peer ?? "")) {
              outgoing.setHeader("X-Coach-Guest", "1");
            }
          });
        },
      },
    },
  },
});
