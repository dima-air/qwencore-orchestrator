/**
 * @file jwtPayload.ts
 * @description Декодирование payload JWT без проверки подписи (только для UI; авторизация на сервере).
 * @created 2026-03-27
 */

import { getToken } from "@/api/client";

export function parseJwtPayload(token: string): Record<string, unknown> | null {
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const b64 = parts[1].replace(/-/g, "+").replace(/_/g, "/");
    const padded = b64 + "=".repeat((4 - (b64.length % 4)) % 4);
    const json = atob(padded);
    return JSON.parse(json) as Record<string, unknown>;
  } catch {
    return null;
  }
}

export function currentUserIsAdmin(): boolean {
  const t = getToken();
  if (!t) return false;
  const p = parseJwtPayload(t);
  return p?.role === "admin";
}

/** Доступ к разделу учёта трудозатрат (совпадает с backend: admin | labor_user). */
export function currentUserHasLaborAccess(): boolean {
  if (currentUserIsAdmin()) return true;
  const t = getToken();
  if (!t) return false;
  const p = parseJwtPayload(t);
  return p?.role === "labor_user";
}
