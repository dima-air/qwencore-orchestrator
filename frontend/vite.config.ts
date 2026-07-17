import { readFileSync } from "node:fs";
import { defineConfig, loadEnv } from "vite";
import vue from "@vitejs/plugin-vue";
import vuetify from "vite-plugin-vuetify";
import { fileURLToPath, URL } from "node:url";

const pkgPath = fileURLToPath(new URL("./package.json", import.meta.url));
const pkg = JSON.parse(readFileSync(pkgPath, "utf-8")) as { version: string };

export default defineConfig(({ mode }) => {
  const root = fileURLToPath(new URL(".", import.meta.url));
  const env = loadEnv(mode, root, "");
  /** URL uvicorn в dev. Файл `.env.development.local`: `SMARTLMS_DEV_API_URL=...` (если :8000 занят). */
  const devApiTarget =
    env.SMARTLMS_DEV_API_URL || process.env.SMARTLMS_DEV_API_URL || "http://127.0.0.1:8000";

  return {
    define: {
      __SLMS_UI_VERSION__: JSON.stringify(pkg.version),
    },
    plugins: [vue(), vuetify({ autoImport: true })],
    resolve: {
      alias: {
        "@": fileURLToPath(new URL("./src", import.meta.url)),
      },
    },
    server: {
      port: 5173,
      proxy: {
        "/api": {
          target: devApiTarget,
          changeOrigin: true,
          configure(proxy) {
            proxy.on("error", (_err, _req, res) => {
              const r = res as { writeHead?: (c: number, h: Record<string, string>) => void; end?: (b: string) => void };
              if (typeof r?.writeHead === "function" && typeof r?.end === "function") {
                r.writeHead(502, { "Content-Type": "application/json; charset=utf-8" });
                r.end(
                  JSON.stringify({
                    detail:
                      `Бэкенд не отвечает (${devApiTarget}). Запустите uvicorn (smartlms/backend). Если порт 8000 занят — задайте SMARTLMS_DEV_API_URL в smartlms/frontend/.env.development.local и перезапустите Vite. Если процесс API падает — в smartlms/.env нужен DEBUG=true при плейсхолдерном JWT_SECRET (см. .env.example).`,
                  }),
                );
              }
            });
          },
        },
        "/openapi.json": { target: devApiTarget, changeOrigin: true },
        "/docs": { target: devApiTarget, changeOrigin: true },
        "/redoc": { target: devApiTarget, changeOrigin: true },
      },
    },
  };
});
