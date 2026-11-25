import { defineConfig } from "vite";
import preact from "@preact/preset-vite";

// One build for every target: the browser (any static host), and the Mac/Windows app (Tauri loads dist/ from disk, hence the
// relative `base`). The dev server runs on 5173, one of the origins the API allows (cococap/api/app.py DEFAULT_ORIGINS).
export default defineConfig({
  plugins: [preact()],
  base: "./",
  clearScreen: false, // keep Tauri's Rust output visible in `tauri dev`
  server: { port: Number(process.env.APP_PORT ?? 5173), strictPort: true }, // ./play uses 5175
  build: {
    target: "es2022",
    chunkSizeWarningLimit: 1800, // Phaser is one big chunk, loaded only when a scene opens
  },
});
