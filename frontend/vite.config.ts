import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const apiProxyTarget = process.env.MODEL_LOUNGE_API_PROXY ?? "http://localhost:8031";

export default defineConfig({
  plugins: [react()],
  server: {
    port: Number(process.env.FE_DEV_PORT) || 3042,
    host: true,
    proxy: {
      "/api": {
        target: apiProxyTarget,
        changeOrigin: true,
      },
    },
  },
  build: {
    outDir: "dist",
  },
});
