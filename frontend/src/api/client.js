// Tanak omotac oko fetch-a: dodaje JWT, parsira greške i javlja kada sesija istekne.
export const API_BASE = "/api";
const TOKEN_KEY = "fin_token";

let unauthorizedHandler = null;

export function setUnauthorizedHandler(fn) {
  unauthorizedHandler = fn;
}

export function getToken() {
  return localStorage.getItem(TOKEN_KEY);
}

export function setToken(token) {
  if (token) localStorage.setItem(TOKEN_KEY, token);
  else localStorage.removeItem(TOKEN_KEY);
}

export class ApiError extends Error {
  constructor(status, message, data) {
    super(message);
    this.status = status;
    this.data = data;
  }
}

export function errorMessage(data, status) {
  const detail = data && data.detail;
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) return detail.map((d) => d.msg || JSON.stringify(d)).join("; ");
  if (detail && typeof detail === "object" && detail.message) return detail.message;
  if (status === 503) return "Servis trenutno nije dostupan";
  return `Greška (${status})`;
}

export async function request(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  const token = getToken();
  if (auth && token) headers.Authorization = `Bearer ${token}`;
  let res;
  try {
    res = await fetch(`${API_BASE}${path}`, {
      method,
      headers,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "Server nije dostupan. Proverite vezu.");
  }
  if (res.status === 204) return null;
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    if (res.status === 401 && auth && token && unauthorizedHandler) unauthorizedHandler();
    throw new ApiError(res.status, errorMessage(data, res.status), data);
  }
  return data;
}

export function streamUrl(trackId) {
  return `${API_BASE}/catalog/tracks/${trackId}/stream?token=${encodeURIComponent(getToken() || "")}`;
}
