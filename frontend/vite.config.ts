import { defineConfig } from "vitest/config";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import react from "@vitejs/plugin-react";

const backendTarget = process.env.MYROLL_BACKEND_URL ?? "http://127.0.0.1:8000";

export default defineConfig({
  plugins: [
    react(),
    {
      // The browser only needs the titles and filters until a GM opens a map.
      name: "myroll-atlas",
      resolveId(id) {
        if (id === "virtual:myroll-atlas") return "\0" + id;
      },
      load(id) {
        if (id !== "\0virtual:myroll-atlas") return;
        const plans: Record<string, unknown> = {};
        const pathToRelief = fileURLToPath(new URL("../bundled/terrain/atlas-v1/relief.json", import.meta.url));
        this.addWatchFile(pathToRelief);
        const relief = JSON.parse(readFileSync(pathToRelief, "utf8"));
        for (const file of ["collection", "expansion", "plans"]) {
          const path = fileURLToPath(new URL(`../bundled/terrain/atlas-v1/${file}.json`, import.meta.url));
          this.addWatchFile(path);
          const data = JSON.parse(readFileSync(path, "utf8"));
          for (const key of Object.keys(data)) {
            const { title, about, decks, boss, crawl } = data[key];
            plans[key] = {
              title,
              about,
              levels: decks.length + 1,
              landscape: relief[key]?.landscape,
              boss,
              crawl,
              isNew: file === "collection"
            };
          }
        }
        return "export default " + JSON.stringify(plans);
      }
    }
  ],
  server: {
    host: "127.0.0.1",
    port: Number(process.env.MYROLL_FRONTEND_PORT ?? 5173),
    proxy: {
      "/api": backendTarget,
      "/health": backendTarget
    }
  },
  test: {
    environment: "jsdom",
    setupFiles: "./src/test/setup.ts",
    globals: true,
    include: ["src/**/*.test.ts", "src/**/*.test.tsx"]
  }
});
