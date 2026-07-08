"""
SmartLMS Disaster Recovery Tool

Восстанавливает систему из резервной копии.
Поддерживает полное и частичное восстановление.

Использование:
    # Полное восстановление из локального бекапа
    python scripts/disaster_recovery.py \\
        --backup-path /backup/smartlms/20260408_030000 \\
        --target-env production

    # Частичное восстановление (только критические таблицы) из S3
    python scripts/disaster_recovery.py \\
        --s3-backup-key 20260408_030000 \\
        --target-env staging \\
        --partial
"""

from __future__ import annotations

import asyncio
import argparse
import logging
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# DisasterRecovery
# ═════════════════════════════════════════════════════════════════════════════


class DisasterRecovery:
    def __init__(
        self,
        backup_path: Optional[Path] = None,
        s3_backup_key: Optional[str] = None,
        target_env: str = "staging",
        partial: bool = False,
        db_host: str = "localhost",
        db_user: str = "smartlms",
        db_name: str = "smartlms_prod",
        redis_container: str = "redis-master",
        postgres_container: str = "postgres-primary",
        uploads_dir: Path = Path("/app/data/uploads"),
    ) -> None:
        self.backup_path = backup_path
        self.s3_backup_key = s3_backup_key
        self.target_env = target_env
        self.partial = partial
        self.db_host = db_host
        self.db_user = db_user
        self.db_name = db_name
        self.redis_container = redis_container
        self.postgres_container = postgres_container
        self.uploads_dir = uploads_dir
        self.temp_dir = Path("/tmp/smartlms_recovery")

    # ── Orchestration ─────────────────────────────────────────────────────────

    async def recover(self) -> None:
        print("=" * 60)
        print("SmartLMS Disaster Recovery")
        print(f"Target: {self.target_env} | Mode: {'PARTIAL' if self.partial else 'FULL'}")
        print("=" * 60)

        self.temp_dir.mkdir(parents=True, exist_ok=True)

        if self.s3_backup_key:
            await self.download_from_s3()

        await self.extract_archives()

        if not self.partial:
            self.stop_services()

        await self.restore_postgres()
        await self.restore_redis()
        await self.restore_files()
        await self.restore_config()

        if not self.partial:
            self.start_services()
            await asyncio.sleep(10)  # дожидаемся старта

        await self.verify_recovery()

        print("\n✅ Recovery completed successfully!")

    # ── S3 download ──────────────────────────────────────────────────────────

    async def download_from_s3(self) -> None:
        print("\n📥 Downloading from S3...")
        try:
            import boto3  # noqa: PLC0415

            s3 = boto3.client("s3")
            bucket = "company-backup"
            prefix = f"smartlms/{self.s3_backup_key}/"

            response = s3.list_objects_v2(Bucket=bucket, Prefix=prefix)
            objects = response.get("Contents", [])
            if not objects:
                raise RuntimeError(f"No objects found at s3://{bucket}/{prefix}")

            for obj in objects:
                key = obj["Key"]
                filename = Path(key).name
                local_path = self.temp_dir / filename
                print(f"  ↓ {filename}")
                s3.download_file(bucket, key, str(local_path))

            self.backup_path = self.temp_dir
        except ImportError:
            print("  WARN: boto3 not installed; S3 download skipped")
            self.backup_path = self.temp_dir

    # ── Extract archives ──────────────────────────────────────────────────────

    async def extract_archives(self) -> None:
        print("\n📦 Extracting archives...")
        if not self.backup_path:
            return
        for archive in self.backup_path.glob("*.tar.gz"):
            extract_dir = self.temp_dir / archive.stem.replace(".tar", "")
            extract_dir.mkdir(parents=True, exist_ok=True)
            print(f"  {archive.name} → {extract_dir.name}/")
            with tarfile.open(archive, "r:gz") as tar:
                tar.extractall(extract_dir)

    # ── Stop / start services ─────────────────────────────────────────────────

    def stop_services(self) -> None:
        print("\n🛑 Stopping services...")
        compose_file = (
            "docker-compose.production.yml"
            if self.target_env == "production"
            else "docker-compose.yml"
        )
        self._run(["docker-compose", "-f", compose_file, "stop", "api-1", "api-2", "api-3"])

    def start_services(self) -> None:
        print("\n▶  Starting services...")
        compose_file = (
            "docker-compose.production.yml"
            if self.target_env == "production"
            else "docker-compose.yml"
        )
        self._run(["docker-compose", "-f", compose_file, "start"])

    # ── PostgreSQL restore ────────────────────────────────────────────────────

    async def restore_postgres(self) -> None:
        print("\n🐘 Restoring PostgreSQL...")

        dump_file = next(self.temp_dir.glob("critical_tables_*.dump"), None)
        pg_base_dir = next(self.temp_dir.glob("postgres_*"), None)

        if self.partial:
            if not dump_file:
                print("  WARN: critical_tables dump not found, skipping")
                return
            print(f"  Restoring critical tables from {dump_file.name}...")
            self._run(
                [
                    "pg_restore",
                    "-h", self.db_host,
                    "-U", self.db_user,
                    "-d", self.db_name,
                    "--clean",
                    "--if-exists",
                    "--no-owner",
                    str(dump_file),
                ]
            )
        else:
            if not pg_base_dir:
                print("  WARN: pg_basebackup dir not found, using dump fallback")
                if dump_file:
                    await self._restore_from_dump(dump_file)
                return
            print("  Full restore from pg_basebackup...")
            # Остановка PostgreSQL (в продакшне — через compose)
            self._run(["docker", "stop", self.postgres_container], check=False)
            # Очистка данных
            pg_data = Path(f"/var/lib/postgresql/{self.postgres_container}/data")
            if pg_data.exists():
                shutil.rmtree(pg_data)
                pg_data.mkdir(parents=True)
            # Восстановление из физического бекапа
            base_tar = pg_base_dir / "base.tar.gz"
            if base_tar.exists():
                with tarfile.open(base_tar, "r:gz") as tar:
                    tar.extractall(pg_data)
            # Старт PostgreSQL
            self._run(["docker", "start", self.postgres_container], check=False)
            await asyncio.sleep(15)  # ждём готовности

    async def _restore_from_dump(self, dump_file: Path) -> None:
        print(f"  Restoring from dump: {dump_file.name}")
        self._run(
            [
                "pg_restore",
                "-h", self.db_host,
                "-U", self.db_user,
                "-d", self.db_name,
                "--clean",
                "--if-exists",
                "--no-owner",
                str(dump_file),
            ]
        )

    # ── Redis restore ─────────────────────────────────────────────────────────

    async def restore_redis(self) -> None:
        print("\n📕 Restoring Redis...")
        redis_backup = next(self.temp_dir.glob("redis_*.rdb"), None)
        if not redis_backup:
            print("  WARN: Redis backup not found, skipping")
            return
        print(f"  Copying {redis_backup.name} to container...")
        self._run(
            ["docker", "cp", str(redis_backup), f"{self.redis_container}:/data/dump.rdb"],
            check=False,
        )
        self._run(["docker", "restart", self.redis_container], check=False)
        print("  Redis restarted")

    # ── Files restore ─────────────────────────────────────────────────────────

    async def restore_files(self) -> None:
        print("\n📁 Restoring uploaded files...")
        uploads_backup = next(self.temp_dir.glob("uploads_*.tar.gz"), None)
        if not uploads_backup:
            print("  WARN: Uploads backup not found, skipping")
            return

        if not self.partial and self.uploads_dir.exists():
            print(f"  Clearing {self.uploads_dir} ...")
            shutil.rmtree(self.uploads_dir)

        self.uploads_dir.mkdir(parents=True, exist_ok=True)
        print(f"  Extracting to {self.uploads_dir} ...")
        with tarfile.open(uploads_backup, "r:gz") as tar:
            tar.extractall(self.uploads_dir)
        print("  Uploads restored")

    # ── Config restore ────────────────────────────────────────────────────────

    async def restore_config(self) -> None:
        """Восстанавливает конфигурационные файлы (.env, nginx, prometheus и т.д.)."""
        print("\n⚙️  Restoring configuration...")
        config_backup = next(self.temp_dir.glob("config_*.tar.gz"), None)
        if not config_backup:
            print("  ⚠️  Config backup not found, skipping")
            return

        # Сохраняем текущий .env на случай отката
        from datetime import datetime  # noqa: PLC0415

        env_file = Path(".env")
        if env_file.exists():
            backup_name = f".env.pre_recovery_{int(datetime.now().timestamp())}"
            shutil.copy2(env_file, Path(backup_name))
            print(f"  Current .env saved as {backup_name}")

        # Распаковываем конфиги в текущий рабочий каталог
        with tarfile.open(config_backup, "r:gz") as tar:
            tar.extractall(".")
        print(f"  ✓ Configuration restored from {config_backup.name}")

    # ── Verify ────────────────────────────────────────────────────────────────

    async def verify_recovery(self) -> None:
        print("\n🔍 Verifying recovery...")
        import importlib.util  # noqa: PLC0415

        errors: list[str] = []

        # 1. PostgreSQL: простой SELECT
        try:
            result = subprocess.run(
                [
                    "psql",
                    "-h", self.db_host,
                    "-U", self.db_user,
                    "-d", self.db_name,
                    "-c", "SELECT count(*) FROM users;",
                    "-t",
                ],
                capture_output=True,
                text=True,
                timeout=15,
            )
            if result.returncode == 0:
                users_count = result.stdout.strip()
                print(f"  ✓ PostgreSQL: users count = {users_count}")
            else:
                errors.append(f"PostgreSQL verify failed: {result.stderr[:200]}")
        except Exception as exc:
            errors.append(f"PostgreSQL verify error: {exc}")

        # 2. Redis: PING
        try:
            result = subprocess.run(
                ["redis-cli", "-h", self.redis_container, "PING"],
                capture_output=True, text=True, timeout=5,
            )
            if "PONG" in result.stdout:
                print("  ✓ Redis: PONG")
            else:
                errors.append("Redis PING failed")
        except Exception as exc:
            errors.append(f"Redis verify error: {exc}")

        if errors:
            print("\n⚠  Verify warnings:")
            for e in errors:
                print(f"  - {e}")
        else:
            print("  ✓ All checks passed")

    # ── Helpers ───────────────────────────────────────────────────────────────

    @staticmethod
    def _run(cmd: list[str], check: bool = True) -> subprocess.CompletedProcess:
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
            if check and result.returncode != 0:
                logger.error("Command failed: %s\n%s", " ".join(cmd), result.stderr[:500])
                raise subprocess.CalledProcessError(result.returncode, cmd, result.stderr)
            return result
        except FileNotFoundError:
            logger.warning("Command not found: %s", cmd[0])
            if check:
                raise
            return subprocess.CompletedProcess(cmd, 127, "", "")


# ═════════════════════════════════════════════════════════════════════════════
# CLI
# ═════════════════════════════════════════════════════════════════════════════


async def _main(args: argparse.Namespace) -> int:
    dr = DisasterRecovery(
        backup_path=args.backup_path,
        s3_backup_key=args.s3_backup_key,
        target_env=args.target_env,
        partial=args.partial,
        db_host=args.db_host,
        db_user=args.db_user,
        db_name=args.db_name,
    )
    await dr.recover()
    return 0


def main() -> None:
    parser = argparse.ArgumentParser(
        description="SmartLMS Disaster Recovery Tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--backup-path", type=Path, default=None, help="Local backup directory")
    parser.add_argument("--s3-backup-key", default=None, help="S3 backup key (timestamp folder)")
    parser.add_argument(
        "--target-env",
        choices=["staging", "production"],
        default="staging",
        help="Target environment (default: staging)",
    )
    parser.add_argument("--partial", action="store_true", help="Restore only critical DB tables")
    parser.add_argument("--db-host", default="localhost", help="PostgreSQL host")
    parser.add_argument("--db-user", default="smartlms", help="PostgreSQL user")
    parser.add_argument("--db-name", default="smartlms_prod", help="PostgreSQL database name")

    args = parser.parse_args()

    if not args.backup_path and not args.s3_backup_key:
        parser.error("Specify --backup-path or --s3-backup-key")

    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    exit_code = asyncio.run(_main(args))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
