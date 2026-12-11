import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";

// U razvoju (npm run dev) /api/* se prosledjuje servisima pokrenutim lokalno (scripts/run-local.sh).
const local = (port, prefix) => ({
  target: `http://localhost:${port}`,
  changeOrigin: true,
  rewrite: (p) => p.replace(new RegExp(`^/api/${prefix}`), `/${prefix}`),
});

const proxy = {
  "/api/auth": local(8001, "auth"),
  "/api/catalog": local(8002, "catalog"),
  "/api/ingestion": local(8003, "ingestion"),
  "/api/playlists": local(8004, "playlists"),
  "/api/history": local(8005, "history"),
  "/api/recommendations": local(8006, "recommendations"),
};

export default defineConfig({
  plugins: [react()],
  server: { port: 5173, proxy },
  preview: { port: 4173, proxy },
  test: {
    environment: "jsdom",
    globals: true,
    setupFiles: ["./src/test/setup.js"],
    include: ["src/**/*.test.{js,jsx}"],
    coverage: {
      provider: "v8",
      reporter: ["text", "html", "lcov", "json-summary"],
      include: ["src/**/*.{js,jsx}"],
      exclude: ["src/main.jsx", "src/test/**", "src/**/*.test.{js,jsx}"],
      thresholds: { lines: 70, statements: 70, functions: 70, branches: 60 },
    },
  },
});
