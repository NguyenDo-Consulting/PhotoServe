import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// "npm run dev" shows the pages from here with data from a running PhotoServe.
const server = process.env.PHOTOSERVE_URL ?? "http://localhost:8092";

export default defineConfig({
  plugins: [react()],
  publicDir: "../public", // Icons and manifest.json
  server: {
    proxy: { "/api": server, "/preview.jpg": server, "/original": server },
  },
});
