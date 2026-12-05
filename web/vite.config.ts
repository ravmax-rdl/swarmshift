import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

// Relative asset paths, so the same build works on Cloudflare Pages and behind `swarmshift serve`.
export default defineConfig({ plugins: [react()], base: "./" });
