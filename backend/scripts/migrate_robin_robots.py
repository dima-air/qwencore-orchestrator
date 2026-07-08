"""
Утилита массовой миграции Robin-роботов в SmartLMS.

Сканирует директорию на наличие файлов *.itrobot / *.rfs,
прогоняет каждый через парсер + транспилятор Robin, сохраняет
результат в таблицы ScenarioDefinition и RobinImport.

Использование:
    cd smartlms/backend
    python scripts/migrate_robin_robots.py \\
        --input-dir /path/to/robots \\
        --min-score 70 \\
        --dry-run

Флаги:
    --input-dir   Директория с Robin-файлами (обязательно).
    --min-score   Минимальный compatibility_score для сохранения (default 70).
    --dry-run     Разбор и анализ без записи в БД.
    --batch-size  Параллельных задач за раз (default 10).
    --auto-test   Запустить sandbox-проверку для роботов с score ≥ 80.
    --output-json Путь для сохранения JSON-отчёта (default auto-generated).
"""

from __future__ import annotations

import asyncio
import argparse
import json
import logging
import re
import sys
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

# ── Добавляем родительский каталог в sys.path для импорта app-пакетов ────────
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import SessionLocal  # noqa: E402
from app import models  # noqa: E402

logger = logging.getLogger(__name__)


# ═════════════════════════════════════════════════════════════════════════════
# MigrationReport
# ═════════════════════════════════════════════════════════════════════════════


@dataclass
class MigrationReport:
    total_files: int = 0
    processed: int = 0
    successful: int = 0
    partial: int = 0
    failed: int = 0
    skipped: int = 0

    high_compatibility: list[str] = field(default_factory=list)
    medium_compatibility: list[str] = field(default_factory=list)
    low_compatibility: list[str] = field(default_factory=list)
    failed_files: list[dict[str, Any]] = field(default_factory=list)

    def add_result(
        self,
        filename: str,
        score: int,
        status: str,
        error: str | None = None,
    ) -> None:
        self.processed += 1
        match status:
            case "success":
                self.successful += 1
                if score >= 90:
                    self.high_compatibility.append(filename)
                elif score >= 70:
                    self.medium_compatibility.append(filename)
                else:
                    self.low_compatibility.append(filename)
            case "partial":
                self.partial += 1
                self.medium_compatibility.append(filename)
            case "failed":
                self.failed += 1
                self.failed_files.append({"filename": filename, "error": error or "Unknown error"})
            case "skipped":
                self.skipped += 1

    def to_json(self) -> str:
        return json.dumps(asdict(self), indent=2, ensure_ascii=False)

    def print_summary(self) -> None:
        print("\n" + "=" * 60)
        print("MIGRATION SUMMARY")
        print("=" * 60)
        print(f"Total files:        {self.total_files}")
        print(f"Processed:          {self.processed}")
        print(f"  Successful:       {self.successful}")
        print(f"  Partial:          {self.partial}")
        print(f"  Skipped:          {self.skipped}")
        print(f"  Failed:           {self.failed}")
        print("-" * 60)
        print(f"High   (≥90%): {len(self.high_compatibility)}")
        print(f"Medium (70-89%): {len(self.medium_compatibility)}")
        print(f"Low    (<70%): {len(self.low_compatibility)}")
        if self.failed_files:
            print("\nFailed files:")
            for f in self.failed_files[:10]:
                print(f"  - {f['filename']}: {str(f['error'])[:100]}")
            if len(self.failed_files) > 10:
                print(f"  ... and {len(self.failed_files) - 10} more")


# ═════════════════════════════════════════════════════════════════════════════
# Stub-парсер / транспилятор (до появления реальных сервисов)
# ═════════════════════════════════════════════════════════════════════════════


def _slugify(text: str) -> str:
    text = text.lower().strip()
    text = re.sub(r"[^\w\s-]", "", text, flags=re.UNICODE)
    text = re.sub(r"[\s_-]+", "_", text)
    return text[:64] or "robot"


def _parse_robot_file(filepath: Path, _content: str) -> SimpleNamespace:
    """
    Минимальный парсер имени и формата Robin-файла.
    В production заменяется реальным RobinParser (из будущего пакета).
    """
    return SimpleNamespace(
        name=filepath.stem,
        slug=_slugify(filepath.stem),
        steps=[],
        variables=[],
        source_format=filepath.suffix.lstrip("."),  # "itrobot" | "rfs"
    )


def _transpile_robot(parsed: SimpleNamespace) -> SimpleNamespace:
    """
    Stub-транспилятор → возвращает базовый сгенерированный код.
    В production заменяется RobinTranspiler.transpile().
    """
    score = 75  # по умолчанию medium

    code = (
        f'"""Auto-migrated from Robin: {parsed.name}"""\n\n'
        "async def run_scenario(params: dict, progress=None) -> dict:\n"
        f'    """Сценарий {parsed.name}"""\n'
        "    # TODO: заполнить шаги после ручной проверки отчёта\n"
        "    return {}\n"
    )

    return SimpleNamespace(
        slug=parsed.slug,
        title=parsed.name,
        generated_code=code,
        compatibility_score=score,
        scenario_type="api",
        parameters_schema={"type": "object", "properties": {}},
        unsupported_actions=[],
        warnings=["Код сгенерирован из Robin-stub; требует ревью"],
        estimated_reliability=score / 100,
    )


# ═════════════════════════════════════════════════════════════════════════════
# RobinMigrator
# ═════════════════════════════════════════════════════════════════════════════


class RobinMigrator:
    def __init__(
        self,
        input_dir: Path,
        min_score: int = 70,
        dry_run: bool = False,
        batch_size: int = 10,
        auto_test: bool = False,
    ) -> None:
        self.input_dir = input_dir
        self.min_score = min_score
        self.dry_run = dry_run
        self.batch_size = batch_size
        self.auto_test = auto_test
        self.report = MigrationReport()

    async def migrate_all(self) -> MigrationReport:
        robot_files = sorted(
            list(self.input_dir.glob("**/*.itrobot"))
            + list(self.input_dir.glob("**/*.rfs"))
        )
        self.report.total_files = len(robot_files)
        print(f"Found {len(robot_files)} Robin robot files in {self.input_dir}")

        if self.dry_run:
            print("[DRY RUN] No changes will be persisted to the database.")

        for i in range(0, len(robot_files), self.batch_size):
            batch = robot_files[i : i + self.batch_size]
            batch_num = i // self.batch_size + 1
            total_batches = (len(robot_files) + self.batch_size - 1) // self.batch_size
            print(
                f"\nBatch {batch_num}/{total_batches} "
                f"(files {i + 1}–{min(i + self.batch_size, len(robot_files))})"
            )
            tasks = [self.migrate_single(f) for f in batch]
            await asyncio.gather(*tasks, return_exceptions=True)

        return self.report

    async def migrate_single(self, filepath: Path) -> bool:
        print(f"  {filepath.name} ...", end=" ", flush=True)
        try:
            content = filepath.read_text(encoding="utf-8", errors="replace")
            parsed = _parse_robot_file(filepath, content)
            result = _transpile_robot(parsed)

            if result.compatibility_score < self.min_score:
                print(f"SKIP (score {result.compatibility_score}% < {self.min_score}%)")
                self.report.add_result(filepath.name, result.compatibility_score, "skipped")
                return False

            status = "success" if result.compatibility_score >= 90 else "partial"
            print(f"OK score={result.compatibility_score}% type={result.scenario_type}")

            if not self.dry_run:
                await self._save_to_db(filepath, result)

            if self.auto_test and result.compatibility_score >= 80:
                passed = await self._run_auto_test(result)
                if not passed:
                    print(f"    ⚠ Auto-test failed for {filepath.name}")

            self.report.add_result(filepath.name, result.compatibility_score, status)
            return True

        except Exception as exc:
            short_err = str(exc)[:120]
            print(f"FAIL {short_err}")
            logger.exception("migrate_single failed for %s", filepath)
            self.report.add_result(filepath.name, 0, "failed", short_err)
            return False

    async def _save_to_db(self, filepath: Path, result: SimpleNamespace) -> None:
        """Сохраняет ScenarioDefinition и запись RobinImport в транзакции."""
        with SessionLocal() as db:
            existing = (
                db.query(models.ScenarioDefinition)
                .filter_by(slug=result.slug)
                .first()
            )
            if existing:
                existing.compiled_python = result.generated_code
                existing.is_active = True
            else:
                db.add(
                    models.ScenarioDefinition(
                        slug=result.slug,
                        title=result.title,
                        scenario_type=result.scenario_type,
                        compiled_python=result.generated_code,
                        parameters_schema=result.parameters_schema,
                        source="robin_import",
                        is_active=True,
                    )
                )

            # Запись в историю импортов
            db.add(
                models.RobinImport(
                    source_filename=filepath.name,
                    source_format=filepath.suffix.lstrip("."),
                    slug=result.slug,
                    title=result.title,
                    compatibility_score=result.compatibility_score,
                    generated_code=result.generated_code,
                    parameters_schema=result.parameters_schema,
                    validation_report={
                        "warnings": result.warnings,
                        "unsupported_actions": result.unsupported_actions,
                        "estimated_reliability": result.estimated_reliability,
                    },
                    robot_type=result.scenario_type,
                    status="imported" if result.compatibility_score >= 90 else "partial",
                )
            )
            db.commit()

    async def _run_auto_test(self, result: SimpleNamespace) -> bool:
        """Запускает ScenarioSecurityAnalyzer как минимальный авто-тест."""
        try:
            from app.services.scenario_sandbox import security_analyzer  # noqa: PLC0415

            report = security_analyzer.analyze(result.generated_code)
            return report.is_safe
        except Exception as exc:
            logger.debug("auto_test error: %s", exc)
            return False


# ═════════════════════════════════════════════════════════════════════════════
# CLI
# ═════════════════════════════════════════════════════════════════════════════


async def _main(args: argparse.Namespace) -> int:
    migrator = RobinMigrator(
        input_dir=args.input_dir,
        min_score=args.min_score,
        dry_run=args.dry_run,
        batch_size=args.batch_size,
        auto_test=args.auto_test,
    )
    report = await migrator.migrate_all()

    # Сохраняем JSON-отчёт
    output_path: Path = args.output_json or Path(
        f"migration_report_{datetime.now():%Y%m%d_%H%M%S}.json"
    )
    output_path.write_text(report.to_json(), encoding="utf-8")
    print(f"\nReport saved → {output_path}")

    report.print_summary()

    if report.failed > 0:
        return 1
    if report.successful == report.total_files:
        return 0
    return 2  # partial success


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Migrate Robin robots (.itrobot/.rfs) to SmartLMS ScenarioDefinitions",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument("--input-dir", type=Path, required=True, help="Directory with Robin files")
    parser.add_argument("--min-score", type=int, default=70, help="Min compatibility score (default 70)")
    parser.add_argument("--dry-run", action="store_true", help="Parse only, do not write to DB")
    parser.add_argument("--batch-size", type=int, default=10, help="Files per parallel batch (default 10)")
    parser.add_argument("--auto-test", action="store_true", help="Run security sandbox for score ≥ 80")
    parser.add_argument("--output-json", type=Path, default=None, help="Output path for JSON report")

    args = parser.parse_args()

    if not args.input_dir.exists():
        print(f"Error: --input-dir does not exist: {args.input_dir}", file=sys.stderr)
        sys.exit(1)

    logging.basicConfig(level=logging.WARNING, format="%(levelname)s %(name)s: %(message)s")
    exit_code = asyncio.run(_main(args))
    sys.exit(exit_code)


if __name__ == "__main__":
    main()
