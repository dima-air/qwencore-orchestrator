/**
 * @file wait-and-migrate.mjs
 * @description Ждёт TCP localhost:5432, затем alembic upgrade head в smartlms/backend (venv).
 */
import { spawnSync } from "node:child_process";
import { createConnection } from "node:net";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const __dir = dirname(fileURLToPath(import.meta.url));
const backend = join(__dir, "..", "backend");
const alembic = join(backend, ".venv", "bin", "alembic");

function waitPort(host, port, timeoutMs) {
  return new Promise((resolve, reject) => {
    const t0 = Date.now();
    const tryOnce = () => {
      const s = createConnection({ host, port }, () => {
        s.end();
        resolve();
      });
      s.on("error", () => {
        s.destroy();
        if (Date.now() - t0 > timeoutMs) {
          reject(new Error(`Таймаут ${timeoutMs} мс: ${host}:${port}`));
        } else {
          setTimeout(tryOnce, 400);
        }
      });
    };
    tryOnce();
  });
}

const timeout = Number(process.env.SMARTLMS_DB_WAIT_MS || 60000);
await waitPort("127.0.0.1", 5432, timeout);
console.log("PostgreSQL отвечает на 127.0.0.1:5432, выполняю alembic upgrade head…");

const r = spawnSync(alembic, ["upgrade", "head"], { cwd: backend, stdio: "inherit" });
process.exit(r.status ?? 1);
