/**
 * Эмиссия Python-фрагментов для конструктора — зеркало backend scenario_compiler.py.
 */

export function safeIdent(name: string, maxLen = 128): boolean {
  const s = name.trim();
  if (!s || s.length > maxLen) return false;
  return /^[A-Za-z_][A-Za-z0-9_]*$/.test(s);
}

export function emitFillValueExpr(cfg: Record<string, unknown>): string {
  const mode = String(cfg.value_mode ?? "literal")
    .trim()
    .toLowerCase();
  if (mode === "variable") {
    const vn = String(cfg.value_variable ?? "").trim();
    if (safeIdent(vn)) return `str(${vn})`;
    return `""`;
  }
  if (mode === "kwarg") {
    const key = String(cfg.value_kwarg_key ?? "").trim();
    if (!safeIdent(key, 64)) return `""`;
    return `str(kwargs.get(${JSON.stringify(key)}, ""))`;
  }
  return JSON.stringify(cfg.value ?? "");
}

/** URL (goto) или строковый аргумент с режимами literal / variable / kwarg */
export function emitUrlOrSelectorArg(cfg: Record<string, unknown>, key = "url"): string {
  const mode = String(cfg.url_mode ?? "literal")
    .trim()
    .toLowerCase();
  if (mode === "variable") {
    const vn = String(cfg.url_variable ?? "").trim();
    if (safeIdent(vn)) return `str(${vn})`;
    return `""`;
  }
  if (mode === "kwarg") {
    const kk = String(cfg.url_kwarg_key ?? "").trim();
    if (!safeIdent(kk, 64)) return `""`;
    return `str(kwargs.get(${JSON.stringify(kk)}, ""))`;
  }
  return JSON.stringify(cfg[key] ?? "");
}

export function keyboardKeyLiteral(key: string): string {
  const k = key.trim();
  if (!k || k.length > 48) return "Enter";
  if (!/^[-\w+]+$/.test(k)) return "Enter";
  return k;
}
