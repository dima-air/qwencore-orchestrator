/**
 * Единый журнал результата запуска сценария (текст + строки таблицы).
 */

export type JournalStatusColor = "success" | "error" | "warning" | "info" | "default";

export type JournalTableRow = {
  row: string;
  step: string;
  status: string;
  statusColor: JournalStatusColor;
  elapsed: string;
  detail: string;
};

function statusColorFromString(s: string): JournalStatusColor {
  const x = s.toLowerCase();
  if (x === "ok" || x === "success" || x === "успех") return "success";
  if (x === "error" || x === "failed" || x === "fail" || x === "ошибка") return "error";
  if (x === "warning" || x === "skip" || x === "skipped") return "warning";
  if (x === "planned" || x === "plan" || x === "план" || x === "info") return "info";
  return "default";
}

function statusLabelRu(s: string): string {
  const x = s.toLowerCase();
  if (x === "ok" || x === "success") return "успех";
  if (x === "error" || x === "failed" || x === "fail") return "ошибка";
  if (x === "warning") return "предупреждение";
  if (x === "skip" || x === "skipped") return "пропуск";
  if (x === "planned" || x === "plan" || x === "план") return "план";
  return s || "—";
}

function formatDynamicActionRu(actionRaw: unknown): string {
  const action = String(actionRaw ?? "").trim();
  if (!action) return "Шаг";
  if (action.includes("goto")) return "Открыть страницу";
  if (action.includes(".click")) return "Клик";
  if (action.includes(".fill")) return "Заполнить поле";
  if (action.includes("keyboard.press")) return "Нажатие клавиши";
  if (action.includes(".wait_for") || action.includes("wait_for_selector")) return "Ожидание элемента";
  if (action.includes(".select_option")) return "Выбор значения";
  if (action.includes(".check")) return "Отметить чекбокс";
  if (action.includes(".uncheck")) return "Снять чекбокс";
  if (action.includes(".screenshot")) return "Скриншот";
  return action;
}

function formatPlannedStepDetail(step: Record<string, unknown>): string {
  const args = Array.isArray(step.args) ? step.args.map((x) => String(x)).join(", ") : "";
  const kw =
    step.kwargs && typeof step.kwargs === "object"
      ? Object.entries(step.kwargs as Record<string, unknown>)
        .map(([k, v]) => `${k}=${String(v)}`)
        .join(", ")
      : "";
  const joined = [args, kw].filter(Boolean).join(" · ");
  return joined || "—";
}

function formatInstallFolderDetail(entry: Record<string, unknown>): string {
  const err = entry.error;
  if (typeof err === "string" && err.length > 0) return err;
  const skip = new Set(["row", "step", "status", "elapsed_ms", "error", "error_type"]);
  const parts: string[] = [];
  for (const [k, v] of Object.entries(entry)) {
    if (skip.has(k)) continue;
    if (v !== null && v !== undefined) parts.push(`${k}: ${typeof v === "string" ? v : JSON.stringify(v)}`);
  }
  return parts.length > 0 ? parts.join(" · ") : "—";
}

function entryToTableRow(entry: Record<string, unknown>, idx: number): JournalTableRow {
  const rowRaw = entry.row;
  const row =
    rowRaw === null || rowRaw === undefined || rowRaw === ""
      ? String(idx + 1)
      : String(rowRaw);
  const stepRaw = entry.step;
  const step =
    typeof stepRaw === "string" || typeof stepRaw === "number"
      ? String(stepRaw)
      : formatDynamicActionRu((entry as { action?: unknown }).action);
  const statusRaw = String(entry.status ?? "ok");
  const elapsed = entry.elapsed_ms;
  const detail =
    typeof entry.detail === "string" && entry.detail.trim()
      ? entry.detail
      : formatInstallFolderDetail(entry);

  return {
    row,
    step,
    status: statusLabelRu(statusRaw),
    statusColor: statusColorFromString(statusRaw),
    elapsed: elapsed !== null && elapsed !== undefined ? String(elapsed) : "—",
    detail,
  };
}

function plannedStepsToRows(steps: unknown[]): JournalTableRow[] {
  return steps.map((x, i) => {
    const row = x && typeof x === "object" ? (x as Record<string, unknown>) : {};
    return {
      row: String(i + 1),
      step: formatDynamicActionRu(row.action),
      status: "план",
      statusColor: "info",
      elapsed: "—",
      detail: formatPlannedStepDetail(row),
    };
  });
}

function errorsToRows(errors: unknown[]): JournalTableRow[] {
  const out: JournalTableRow[] = [];
  let i = 0;
  for (const e of errors) {
    i += 1;
    if (e && typeof e === "object") {
      const o = e as Record<string, unknown>;
      out.push({
        row: String(i),
        step: String(o.step ?? o.code ?? "ошибка"),
        status: "ошибка",
        statusColor: "error",
        elapsed: "—",
        detail: typeof o.message === "string" ? o.message : JSON.stringify(o),
      });
    } else {
      out.push({
        row: String(i),
        step: "ошибка",
        status: "ошибка",
        statusColor: "error",
        elapsed: "—",
        detail: String(e),
      });
    }
  }
  return out;
}

function fallbackSummaryRow(result: Record<string, unknown>): JournalTableRow {
  const ok = result.ok !== false;
  const msg = String(result.message ?? "Готово");
  const extra: string[] = [];
  for (const k of ["updated", "total", "deleted", "processed", "skipped", "row_count", "total_rows"]) {
    if (k in result && result[k] !== undefined && result[k] !== null) {
      extra.push(`${k}=${String(result[k])}`);
    }
  }
  const detail = extra.length ? `${msg} · ${extra.join(" · ")}` : msg;
  return {
    row: "1",
    step: "Итог",
    status: ok ? "успех" : "ошибка",
    statusColor: ok ? "success" : "error",
    elapsed: "—",
    detail,
  };
}

/**
 * Строки таблицы журнала: audit_log → planned_steps → errors → одна строка-резюме.
 */
export function buildJournalRows(_slug: string, result: Record<string, unknown> | null): JournalTableRow[] {
  if (!result) return [];
  const audit = result.audit_log;
  if (Array.isArray(audit) && audit.length > 0) {
    return audit
      .filter((x) => x && typeof x === "object")
      .map((x, idx) => entryToTableRow(x as Record<string, unknown>, idx));
  }
  const planned = result.planned_steps;
  if (Array.isArray(planned) && planned.length > 0) {
    return plannedStepsToRows(planned);
  }
  const errs = result.errors;
  if (Array.isArray(errs) && errs.length > 0) {
    return errorsToRows(errs);
  }
  return [fallbackSummaryRow(result)];
}

/**
 * Краткий текстовый итог под заголовком «Итог выполнения».
 */
export function buildOutcomeLines(result: Record<string, unknown> | null): string[] {
  if (!result) return [];
  const lines: string[] = [];
  const ok = result.ok !== false;
  if (!ok) {
    lines.push("Статус: завершено с ошибкой.");
  } else {
    lines.push("Статус: успешно.");
  }
  if (typeof result.message === "string" && result.message.trim()) {
    lines.push(result.message.trim());
  }
  if (typeof result.error === "string" && result.error.trim()) {
    lines.push(`Ошибка: ${result.error.trim()}`);
  }
  const pairs: string[] = [];
  for (const [k, label] of [
    ["updated", "Обновлено"],
    ["total", "Всего"],
    ["deleted", "Удалено"],
    ["processed", "Обработано"],
    ["skipped", "Пропущено"],
    ["row_count", "Строк данных"],
    ["total_rows", "Строк в отчёте"],
    ["dry_run", "Dry-run"],
    ["debug_screenshot_count", "Скриншотов"],
  ] as const) {
    if (k in result && result[k] !== undefined && result[k] !== null) {
      const v = result[k];
      if (k === "dry_run") {
        pairs.push(`${label}: ${v === true ? "да" : "нет"}`);
      } else {
        pairs.push(`${label}: ${String(v)}`);
      }
    }
  }
  if (typeof result.debug_screenshots_dir === "string" && result.debug_screenshots_dir) {
    pairs.push(`Каталог скриншотов: ${result.debug_screenshots_dir}`);
  }
  if (pairs.length) lines.push(pairs.join(" · "));
  return lines;
}
