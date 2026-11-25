import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// The dev server runs on 5173, one of the origins the API allows by default (cococap/api/app.py DEFAULT_ORIGINS).
export default defineConfig({
  plugins: [preact()],
  server: { port: 5173, strictPort: true },
});
