# SmartLMS frontend

Vue 3 + Vite + Vuetify. **Node.js 20** (см. **`.nvmrc`**, **`package.json` → engines**).

## Команды

```bash
npm install   # или npm ci при наличии package-lock.json
npm run dev
npm run typecheck
npm run lint
npm run build
```

## `package-lock.json` и CI

В GitHub Actions используется **`npm ci`**, если в репозитории есть **`package-lock.json`**.

- Локально: **`npm install`** в этом каталоге и закоммитьте **`package-lock.json`**.
- Без установленного Node: из корня репозитория выполните  
  **`bash smartlms/tools/generate_frontend_package_lock.sh`** (Linux/macOS/WSL) или  
  **`powershell -File smartlms/tools/generate_frontend_package_lock.ps1`** (Windows с Docker).

Прокси в **`vite.config.ts`**: **`/api`**, **`/openapi.json`**, **`/docs`**, **`/redoc`** → бэкенд (по умолчанию **`http://127.0.0.1:8000`**). Другой хост/порт: переменная окружения **`SMARTLMS_DEV_API_URL`** при запуске **`npm run dev`** (например API в Docker на другом адресе).

### Если в консоли: «server connection lost», WebSocket к `:61998` (или другому порту)

1. **Нормально после перезапуска Vite** — при сохранении **`vite.config.ts`** или падении процесса старое HMR-соединение обрывается. Сделайте **полное обновление страницы** (F5 / Ctrl+R), чтобы подтянуть новый клиент и порт.
2. Порт **не 5173** — значит **5173 был занят**, Vite поднялся на свободном (например 61998). Либо откройте URL, который Vite напечатал в терминале, либо освободите 5173 и перезапустите **`npm run dev`**.
3. **Встроенный браузер Cursor** иногда некорректно проксирует **WebSocket** для HMR. Откройте приложение в обычном браузере: **`http://127.0.0.1:5173`** (или тот порт, что показал Vite).
4. Убедитесь, что **`npm run dev`** (фронт) действительно запущен и в терминале нет ошибки после строки **`ready in ...`**.

Без рабочего WebSocket страдает только **горячая перезагрузка**; статическая работа по HTTP (API через прокси) может продолжаться до обрыва вкладки.
