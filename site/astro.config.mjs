// @ts-check
import { defineConfig } from "astro/config"
import react from "@astrojs/react"
import tailwindcss from "@tailwindcss/vite"

// A static site: the model runs in the browser, so there is no server.
export default defineConfig({
  site: "https://sema.angoose.dev",
  integrations: [react()],
  // about.html, not about/index.html: Pages serves /about as it is, with no redirect to /about/.
  build: { format: "file" },
  vite: { plugins: [tailwindcss()] },
})
