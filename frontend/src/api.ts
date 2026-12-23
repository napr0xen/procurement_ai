export type Json = any; // API payloads are validated server-side; screens read the fields they need.

const KEY = "pv-token";
export const token = {
  get: () => sessionStorage.getItem(KEY),
  set: (t: string) => sessionStorage.setItem(KEY, t),
  clear: () => sessionStorage.removeItem(KEY),
};

export class ApiError extends Error {
  constructor(public status: number, message: string) { super(message); }
}

export function errorText(detail: unknown, fallback: string): string {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail))
    return detail.map((d) => `${d.loc?.slice(1).join(" ")}: ${d.msg}`).join("; ");
  return fallback;
}

async function send(method: string, path: string, body?: unknown): Promise<Response> {
  const headers: Record<string, string> = {};
  if (token.get()) headers.Authorization = `Bearer ${token.get()}`;
  if (body && !(body instanceof FormData)) headers["Content-Type"] = "application/json";
  const res = await fetch(`/api${path}`, {
    method,
    headers,
    body: body instanceof FormData ? body : body ? JSON.stringify(body) : undefined,
  });
  if (!res.ok) {
    if (res.status === 401 && token.get() && !path.startsWith("/auth/")) {
      token.clear();
      location.assign("/");
    }
    const data = await res.json().catch(() => ({}));
    throw new ApiError(res.status, errorText(data.detail, `Request failed (${res.status})`));
  }
  return res;
}

export const api = {
  get: (p: string): Promise<Json> => send("GET", p).then((r) => r.json()),
  post: (p: string, b?: unknown): Promise<Json> => send("POST", p, b).then((r) => r.json()),
  patch: (p: string, b: unknown): Promise<Json> => send("PATCH", p, b).then((r) => r.json()),
  put: (p: string, b: unknown): Promise<Json> => send("PUT", p, b).then((r) => r.json()),
  blob: (p: string): Promise<Blob> => send("GET", p).then((r) => r.blob()),
};

export async function download(path: string, filename: string) {
  const url = URL.createObjectURL(await api.blob(path));
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  a.click();
  URL.revokeObjectURL(url);
}

export function money(value: unknown, currency = ""): string {
  if (value === null || value === undefined || value === "") return "—";
  const n = Number(value);
  return `${currency} ${n.toLocaleString("en-GB", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`.trim();
}

export const qty = (v: unknown) => (v === null || v === undefined ? "—" : String(Number(v)));
