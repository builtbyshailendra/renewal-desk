import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";
import { viteSingleFile } from "vite-plugin-singlefile";

// `vite build` makes the app that the service serves. `vite build --mode demo` makes one HTML file with the data inside.
export default defineConfig(({ mode }) => ({
  plugins: mode === "demo" ? [react(), viteSingleFile()] : [react()],
  root: ".",
  build: mode === "demo" ? { outDir: "demo", rollupOptions: { input: "demo.html" } } : { outDir: "dist", assetsInlineLimit: 0 },
  server: { proxy: { "/api": "http://127.0.0.1:8000" } },
}));
