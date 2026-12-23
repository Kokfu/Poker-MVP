// This device's pairing with Coach. Each request carries the token in a header
// that another website cannot send, never in a URL or a cookie.
const TOKEN = "coach.device.v1";
export const UNPAIRED = "coach-unpaired";

export type Access = { level: "host" | "paired" | "guest"; target: string; device?: string };

export function deviceToken(): string {
  try {
    const token = localStorage.getItem(TOKEN) ?? "";
    return /^[A-Za-z0-9_-]{43}$/.test(token) ? token : "";
  } catch { return ""; }
}

/** fetch for Coach, Drills and practice requests. */
export async function coachFetch(path: string, init?: RequestInit): Promise<Response> {
  const token = deviceToken();
  if (!token || !path.startsWith("/api/")) return fetch(path, init);
  const headers = new Headers(init?.headers);
  headers.set("X-Coach-Device", token);
  const response = await fetch(path, { ...init, headers });
  if (response.status === 403) globalThis.dispatchEvent?.(new Event(UNPAIRED));
  return response;
}

export async function whoami(): Promise<Access> {
  const r = await coachFetch("/api/coach/access", { cache: "no-store", redirect: "error" });
  if (r.ok) {
    const body = await r.json();
    if (body?.level === "guest") {
      if (deviceToken()) globalThis.dispatchEvent?.(new Event(UNPAIRED));
      return { level: "guest", target: "guest" };
    }
    if ((body?.level === "host" || body?.level === "paired") && /^[a-f0-9]{64}$/.test(body.target)) {
      return { level: body.level, target: body.target, device: typeof body.device === "string" ? body.device : undefined };
    }
  }
  throw new Error("Cannot verify this Coach server. Reconnect to resume.");
}

/** The database this device can use, or "guest". */
export const access = async () => (await whoami()).target;

export function guessName(agent: string): string {
  if (/iPhone/.test(agent)) return "iPhone";
  if (/iPad/.test(agent)) return "iPad";
  if (/Android/.test(agent)) return "Android phone";
  return "My device";
}

export async function pairDevice(code: string, name: string): Promise<void> {
  try {
    // Check first: a code works once, so it must not be spent on a token this browser cannot keep.
    const kept = localStorage.getItem(TOKEN);
    localStorage.setItem(TOKEN, "test");
    if (kept === null) localStorage.removeItem(TOKEN);
    else localStorage.setItem(TOKEN, kept);
  } catch {
    throw new Error("This browser cannot remember the pairing. Leave private browsing or allow site data, then try again.");
  }
  const response = await fetch("/api/coach/pair", {
    method: "POST", redirect: "error", cache: "no-store",
    headers: { "Content-Type": "application/json" }, body: JSON.stringify({ code, name }),
  });
  const body = await response.json().catch(() => null);
  if (!response.ok || typeof body?.token !== "string") {
    throw new Error(typeof body?.detail === "string" ? body.detail : "Pairing failed. Make a new code and try again.");
  }
  localStorage.setItem(TOKEN, body.token);
}
