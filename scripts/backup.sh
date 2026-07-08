#!/usr/bin/env bash
# SmartLMS Production Backup Script
# Запускать через cron или systemd timer, например каждые 6 часов:
#   0 */6 * * * /opt/smartlms/scripts/backup.sh >> /var/log/smartlms/backup.log 2>&1
#
# Переменные окружения (или задайте ниже):
#   BACKUP_DIR         — куда сохранять локальные архивы (default: /backup/smartlms)
#   RETENTION_DAYS     — сколько дней хранить (default: 30)
#   S3_BUCKET          — s3://bucket/prefix  (если пусто — S3 не используется)
#   DB_HOST            — хост PostgreSQL (default: postgres-primary)
#   DB_USER            — пользователь PG (default: smartlms)
#   PGPASSWORD         — пароль PG (или .pgpass)
#   REDIS_HOST         — хост Redis (default: redis-master)
#   UPLOADS_DIR        — каталог загрузок API (default: /app/data/uploads)
#   WEBHOOK_URL        — URL для уведомлений (slack/teams/mattermost), можно пустым

set -euo pipefail
IFS=$'\n\t'

# ── Конфигурация ──────────────────────────────────────────────────────────────
BACKUP_DIR="${BACKUP_DIR:-/backup/smartlms}"
RETENTION_DAYS="${RETENTION_DAYS:-30}"
S3_BUCKET="${S3_BUCKET:-}"
DB_HOST="${DB_HOST:-postgres-primary}"
DB_USER="${DB_USER:-smartlms}"
DB_NAME="${DB_NAME:-smartlms_prod}"
REDIS_HOST="${REDIS_HOST:-redis-master}"
UPLOADS_DIR="${UPLOADS_DIR:-/app/data/uploads}"
WEBHOOK_URL="${WEBHOOK_URL:-}"
TIMESTAMP="$(date +%Y%m%d_%H%M%S)"
LOG_FILE="${BACKUP_DIR}/backup_${TIMESTAMP}.log"

# ── Утилиты ───────────────────────────────────────────────────────────────────
log()  { echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*" | tee -a "${LOG_FILE}"; }
fail() { log "ERROR: $*"; notify "❌ SmartLMS backup FAILED: $*"; exit 1; }

notify() {
    local msg="$1"
    if [[ -n "${WEBHOOK_URL}" ]]; then
        curl -sf -X POST "${WEBHOOK_URL}" \
             -H "Content-Type: application/json" \
             -d "{\"text\":\"${msg}\"}" || true
    fi
}

# ── 1. Бекап PostgreSQL ───────────────────────────────────────────────────────
backup_postgres() {
    log "PostgreSQL: начало бекапа..."

    local pg_dir="${BACKUP_DIR}/postgres_${TIMESTAMP}"
    mkdir -p "${pg_dir}"

    # Физический base backup (для point-in-time recovery)
    pg_basebackup \
        -h "${DB_HOST}" \
        -U "${DB_USER}" \
        -D "${pg_dir}" \
        -Ft -z -Xs -P \
        -c fast \
    || fail "pg_basebackup failed"

    # Логический дамп критических таблиц (быстрое частичное восстановление)
    pg_dump \
        -h "${DB_HOST}" \
        -U "${DB_USER}" \
        -d "${DB_NAME}" \
        --table=scenario_definitions \
        --table=robin_imports \
        --table=users \
        --table=sdo_connections \
        --table=app_settings \
        --table=recording_sessions \
        -Fc \
        > "${BACKUP_DIR}/critical_tables_${TIMESTAMP}.dump" \
    || fail "pg_dump (critical tables) failed"

    log "PostgreSQL: бекап завершён ($(du -sh "${pg_dir}" | cut -f1))"
}

# ── 2. Бекап Redis ────────────────────────────────────────────────────────────
backup_redis() {
    log "Redis: начало бекапа..."

    # Форсируем сохранение на диск
    redis-cli -h "${REDIS_HOST}" BGSAVE

    # Ждём завершения BGSAVE (максимум 60 секунд)
    local tries=0
    local save_ts_before
    save_ts_before="$(redis-cli -h "${REDIS_HOST}" LASTSAVE)"
    while [[ $tries -lt 30 ]]; do
        sleep 2
        local save_ts_after
        save_ts_after="$(redis-cli -h "${REDIS_HOST}" LASTSAVE)"
        if [[ "${save_ts_after}" -gt "${save_ts_before}" ]]; then break; fi
        ((tries++))
    done

    # Копируем dump.rdb из контейнера
    if command -v docker &>/dev/null; then
        docker cp redis-master:/data/dump.rdb "${BACKUP_DIR}/redis_${TIMESTAMP}.rdb" \
            || log "Предупреждение: docker cp redis не удался, пробуем прямой путь"
    fi

    # Fallback: прямой путь
    [[ -f /data/dump.rdb ]] && \
        cp /data/dump.rdb "${BACKUP_DIR}/redis_${TIMESTAMP}.rdb" || true

    if [[ -f "${BACKUP_DIR}/redis_${TIMESTAMP}.rdb" ]]; then
        log "Redis: бекап завершён"
    else
        log "WARN: Redis бекап не найден, пропускаем"
    fi
}

# ── 3. Бекап загруженных файлов ───────────────────────────────────────────────
backup_files() {
    if [[ ! -d "${UPLOADS_DIR}" ]]; then
        log "WARN: uploads dir не найден (${UPLOADS_DIR}), пропускаем"
        return
    fi

    log "Uploads: начало бекапа..."
    tar -czf "${BACKUP_DIR}/uploads_${TIMESTAMP}.tar.gz" -C "${UPLOADS_DIR}" . \
        || fail "tar (uploads) failed"
    log "Uploads: бекап завершён ($(du -sh "${BACKUP_DIR}/uploads_${TIMESTAMP}.tar.gz" | cut -f1))"
}

# ── 4. Бекап конфигурации ─────────────────────────────────────────────────────
backup_config() {
    log "Config: бекап..."
    local cfg_archive="${BACKUP_DIR}/config_${TIMESTAMP}.tar.gz"

    # Собираем файлы конфигурации (без секретов — только структура)
    local -a config_files=()
    for f in docker-compose.yml docker-compose.production.yml nginx/ prometheus/ grafana/ filebeat/ pgbackrest/; do
        [[ -e "${f}" ]] && config_files+=("${f}")
    done

    if [[ ${#config_files[@]} -gt 0 ]]; then
        tar -czf "${cfg_archive}" "${config_files[@]}" 2>/dev/null || true
        log "Config: бекап завершён"
    else
        log "WARN: конфигурационные файлы не найдены"
    fi
}

# ── 5. Загрузка в S3 ──────────────────────────────────────────────────────────
upload_to_s3() {
    if [[ -z "${S3_BUCKET}" ]]; then
        log "S3: пропускаем (S3_BUCKET не задан)"
        return
    fi

    log "S3: загрузка в ${S3_BUCKET}/${TIMESTAMP}/ ..."
    aws s3 sync \
        "${BACKUP_DIR}/" \
        "${S3_BUCKET}/${TIMESTAMP}/" \
        --storage-class GLACIER_IR \
        --exclude "*.log" \
        --exclude "*.tmp" \
    || fail "aws s3 sync failed"
    log "S3: загрузка завершена"
}

# ── 6. Очистка старых бекапов ─────────────────────────────────────────────────
cleanup_old() {
    log "Cleanup: удаляем файлы старше ${RETENTION_DAYS} дней..."
    find "${BACKUP_DIR}" -maxdepth 1 -type f -mtime +"${RETENTION_DAYS}" -delete
    find "${BACKUP_DIR}" -maxdepth 1 -type d -mtime +"${RETENTION_DAYS}" \
        -not -path "${BACKUP_DIR}" -exec rm -rf {} + 2>/dev/null || true
    log "Cleanup: завершено"
}

# ── 7. Верификация ────────────────────────────────────────────────────────────
verify_backup() {
    log "Verify: проверяем целостность бекапов..."
    local pg_base="${BACKUP_DIR}/postgres_${TIMESTAMP}/base.tar.gz"
    local dump_file="${BACKUP_DIR}/critical_tables_${TIMESTAMP}.dump"

    [[ -s "${pg_base}" ]]   || fail "pg_basebackup: файл пуст или отсутствует"
    [[ -s "${dump_file}" ]] || fail "pg_dump critical_tables: файл пуст или отсутствует"

    # Проверяем дамп через pg_restore --list (без применения)
    pg_restore --list "${dump_file}" > /dev/null \
        || fail "pg_restore --list: дамп повреждён"

    log "Verify: OK"
}

# ── Main ──────────────────────────────────────────────────────────────────────
main() {
    mkdir -p "${BACKUP_DIR}"
    log "===== SmartLMS Backup START (${TIMESTAMP}) ====="

    backup_postgres
    backup_redis
    backup_files
    backup_config
    verify_backup
    upload_to_s3
    cleanup_old

    local total_size
    total_size="$(du -sh "${BACKUP_DIR}" | cut -f1)"
    log "===== SmartLMS Backup COMPLETE (total: ${total_size}) ====="
    notify "✅ SmartLMS backup completed: ${TIMESTAMP} (${total_size})"
}

main "$@"
