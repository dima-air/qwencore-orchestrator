export const TOKEN_KEY = "smartlms_token";

/** Пусто — относительные URL `/api` (прокси Vite или тот же хост). Иначе корень API, напр. `http://127.0.0.1:8000`. */
const API_BASE = (import.meta.env.VITE_API_BASE_URL as string | undefined)?.replace(/\/$/, "") ?? "";

export function buildApiUrl(path: string): string {
  return `${API_BASE}${path}`;
}

const NETWORK_HINT =
  "Запустите API (из корня репо: npm run dev, или uvicorn на :8000). Если UI открыт на другом порте без прокси /api — задайте в smartlms/frontend/.env.development.local переменную VITE_API_BASE_URL=http://127.0.0.1:8000 и добавьте origin UI в CORS_ORIGINS в smartlms/.env.";

function mapFetchError(path: string, err: unknown): Error {
  if (err instanceof TypeError) {
    const msg = (err as Error).message || "";
    if (/fetch|network|load failed|failed to fetch/i.test(msg)) {
      return new Error(`Нет связи с сервером (${buildApiUrl(path)}). ${NETWORK_HINT}`);
    }
  }
  return err instanceof Error ? err : new Error(String(err));
}

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(t: string | null) {
  if (t) localStorage.setItem(TOKEN_KEY, t);
  else localStorage.removeItem(TOKEN_KEY);
}

function parseDetailPayload(text: string): string | null {
  try {
    const j = JSON.parse(text) as { detail?: unknown };
    if (typeof j.detail === "string") return j.detail;
    if (Array.isArray(j.detail)) {
      return j.detail
        .map((x: unknown) => {
          if (x && typeof x === "object" && "msg" in x) return String((x as { msg: string }).msg);
          return String(x);
        })
        .join("; ");
    }
    if (j.detail && typeof j.detail === "object" && j.detail !== null && "error" in j.detail) {
      const o = j.detail as {
        error?: string;
        current_updated_at?: string;
        violations?: unknown;
        warnings?: unknown;
      };
      const msg = o.error || "Ошибка";
      const parts: string[] = [msg];
      if (Array.isArray(o.violations) && o.violations.length) {
        parts.push(o.violations.map(String).join("; "));
      }
      if (Array.isArray(o.warnings) && o.warnings.length) {
        parts.push(`Предупреждения: ${o.warnings.map(String).join("; ")}`);
      }
      if (o.current_updated_at) parts.push(`Актуальная ревизия: ${o.current_updated_at}.`);
      return parts.filter(Boolean).join(" ");
    }
    if (j.detail && typeof j.detail === "object" && j.detail !== null && "errors" in j.detail) {
      const raw = (j.detail as { errors?: unknown }).errors;
      if (Array.isArray(raw)) return raw.map(String).join("; ");
      if (typeof raw === "string") return raw;
    }
  } catch {
    /* not JSON */
  }
  return null;
}

/** Короткое сообщение об ошибке: JSON detail, иначе обрезка HTML/текста. */
function formatHttpErrorBody(status: number, text: string, statusText: string): string {
  const parsed = parseDetailPayload(text);
  if (parsed) return parsed;
  const trimmed = text.replace(/\s+/g, " ").trim();
  if (trimmed.length > 0) {
    const isHtml = /<html[\s>]/i.test(trimmed) || /<body[\s>]/i.test(trimmed);
    const snippet = trimmed.length > 240 ? `${trimmed.slice(0, 240)}…` : trimmed;
    if (isHtml) return `Ответ не JSON (возможно HTML-страница ошибки прокси). ${snippet}`;
    return snippet;
  }
  return statusText || `HTTP ${status}`;
}

export async function apiFetch<T>(
  path: string,
  init: RequestInit & { json?: unknown } = {},
): Promise<T> {
  const headers = new Headers(init.headers);
  headers.set("Accept", "application/json");
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let body = init.body;
  if (init.json !== undefined) {
    headers.set("Content-Type", "application/json");
    body = JSON.stringify(init.json);
  }
  let res: Response;
  try {
    res = await fetch(buildApiUrl(path), { ...init, headers, body });
  } catch (e) {
    throw mapFetchError(path, e);
  }
  if (res.status === 401) {
    const text401 = await res.text();
    const detail401 = parseDetailPayload(text401);
    if (getToken()) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = "/login";
    }
    throw new Error(detail401 || "Нет доступа");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(formatHttpErrorBody(res.status, text, res.statusText));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/** Скачивание бинарного ответа (Excel, файлы) с тем же auth и обработкой ошибок. */
export async function apiDownloadBlob(path: string): Promise<Blob> {
  const headers = new Headers();
  headers.set("Accept", "*/*");
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(buildApiUrl(path), { headers });
  } catch (e) {
    throw mapFetchError(path, e);
  }
  if (res.status === 401) {
    if (getToken()) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = "/login";
    }
    throw new Error("Нет доступа");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(formatHttpErrorBody(res.status, text, res.statusText));
  }
  return res.blob();
}

/** multipart/form-data с тем же поведением, что и apiFetch (401, detail). */
export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const headers = new Headers();
  const token = getToken();
  if (token) headers.set("Authorization", `Bearer ${token}`);
  let res: Response;
  try {
    res = await fetch(buildApiUrl(path), { method: "POST", headers, body: formData });
  } catch (e) {
    throw mapFetchError(path, e);
  }
  if (res.status === 401) {
    const text401 = await res.text();
    const detail401 = parseDetailPayload(text401);
    if (getToken()) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = "/login";
    }
    throw new Error(detail401 || "Нет доступа");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(formatHttpErrorBody(res.status, text, res.statusText));
  }
  if (res.status === 204) return undefined as T;
  return res.json() as Promise<T>;
}

/**
 * multipart POST с событием прогресса (для больших папок). fetch не даёт upload progress — используем XHR.
 */
export function apiUploadWithProgress<T>(
  path: string,
  formData: FormData,
  onProgress: (loaded: number, total: number) => void,
  signal?: AbortSignal,
): Promise<T> {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", buildApiUrl(path));
    const token = getToken();
    if (token) xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (ev) => {
      if (ev.lengthComputable) onProgress(ev.loaded, ev.total);
    };
    const onAbort = () => {
      xhr.abort();
    };
    signal?.addEventListener("abort", onAbort);
    const cleanup = () => {
      signal?.removeEventListener("abort", onAbort);
    };
    xhr.onload = () => {
      cleanup();
      if (xhr.status === 401) {
        const detail401 = parseDetailPayload(xhr.responseText);
        if (getToken()) {
          localStorage.removeItem(TOKEN_KEY);
          window.location.href = "/login";
        }
        reject(new Error(detail401 || "Нет доступа"));
        return;
      }
      if (xhr.status < 200 || xhr.status >= 300) {
        reject(
          new Error(
            formatHttpErrorBody(xhr.status, xhr.responseText, xhr.statusText || ""),
          ),
        );
        return;
      }
      try {
        resolve(JSON.parse(xhr.responseText || "null") as T);
      } catch {
        reject(new Error("Некорректный JSON в ответе"));
      }
    };
    xhr.onerror = () => {
      cleanup();
      reject(mapFetchError(path, new TypeError("Network error")));
    };
    xhr.onabort = () => {
      cleanup();
      reject(new DOMException("Aborted", "AbortError"));
    };
    xhr.send(formData);
  });
}

/** SSE с заголовком Authorization (fetch + ReadableStream). */
export async function openAuthorizedEventStream(
  path: string,
  onEvent: (data: string) => void,
  signal?: AbortSignal,
): Promise<void> {
  const token = getToken();
  if (!token) throw new Error("Нет токена");
  let res: Response;
  try {
    res = await fetch(buildApiUrl(path), {
      cache: "no-store",
      headers: { Accept: "text/event-stream", Authorization: `Bearer ${token}` },
      signal,
    });
  } catch (e) {
    throw mapFetchError(path, e);
  }
  if (res.status === 401) {
    const text401 = await res.text();
    const detail401 = parseDetailPayload(text401);
    if (getToken()) {
      localStorage.removeItem(TOKEN_KEY);
      window.location.href = "/login";
    }
    throw new Error(detail401 || "Нет доступа");
  }
  if (!res.ok) {
    const text = await res.text();
    throw new Error(
      `HTTP ${res.status}: ${formatHttpErrorBody(res.status, text, res.statusText)}`,
    );
  }
  const reader = res.body?.getReader();
  if (!reader) throw new Error("Нет тела ответа");
  const dec = new TextDecoder();
  let buf = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    buf += dec.decode(value, { stream: true });
    const parts = buf.split("\n\n");
    buf = parts.pop() ?? "";
    for (const block of parts) {
      const line = block.split("\n").find((l) => l.startsWith("data: "));
      if (line) onEvent(line.slice(6).trim());
    }
  }
}
