#!/usr/bin/env bash
# Генерация smartlms/frontend/package-lock.json без локального Node (через Docker).
# Требуется: Docker, образ node:20-bookworm-slim (скачивается при первом запуске).
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
FRONTEND="$ROOT/frontend"
if ! command -v docker >/dev/null 2>&1; then
  echo "Ошибка: нужен Docker в PATH." >&2
  exit 1
fi
docker run --rm \
  -u "$(id -u):$(id -g)" \
  -v "$FRONTEND:/app" \
  -w /app \
  node:20-bookworm-slim \
  npm install --no-audit --no-fund
echo "Готово: $FRONTEND/package-lock.json"
