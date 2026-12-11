import { request } from "./client.js";

const qs = (params) => {
  const p = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => {
    if (v !== undefined && v !== null && v !== "") p.set(k, v);
  });
  const s = p.toString();
  return s ? `?${s}` : "";
};

export const authApi = {
  login: (username, password) => request("/auth/login", { method: "POST", body: { username, password }, auth: false }),
  register: (data) => request("/auth/register", { method: "POST", body: data, auth: false }),
  logout: () => request("/auth/logout", { method: "POST" }),
  me: () => request("/auth/me"),
  updateMe: (data) => request("/auth/me", { method: "PUT", body: data }),
  changePassword: (current_password, new_password) =>
    request("/auth/me/password", { method: "PUT", body: { current_password, new_password } }),
};

export const catalogApi = {
  search: (params) => request(`/catalog/search${qs(params)}`),
  genres: () => request("/catalog/genres"),
  stats: () => request("/catalog/stats"),
  track: (id) => request(`/catalog/tracks/${id}`),
};

export const playlistApi = {
  mine: () => request("/playlists"),
  public: (q) => request(`/playlists/public${qs({ q })}`),
  get: (id) => request(`/playlists/${id}`),
  create: (data) => request("/playlists", { method: "POST", body: data }),
  update: (id, data) => request(`/playlists/${id}`, { method: "PUT", body: data }),
  remove: (id) => request(`/playlists/${id}`, { method: "DELETE" }),
  addTrack: (id, trackId) => request(`/playlists/${id}/tracks`, { method: "POST", body: { track_id: trackId } }),
  addTracks: (id, trackIds) =>
    request(`/playlists/${id}/tracks/batch`, { method: "POST", body: { track_ids: trackIds } }),
  removeTrack: (id, trackId) => request(`/playlists/${id}/tracks/${trackId}`, { method: "DELETE" }),
  reorder: (id, trackIds) => request(`/playlists/${id}/tracks/order`, { method: "PUT", body: { track_ids: trackIds } }),
  play: (id) => request(`/playlists/${id}/play`),
};

export const historyApi = {
  event: (data) => request("/history/events", { method: "POST", body: data }),
  list: (params = {}) => request(`/history${qs(params)}`),
  stats: () => request("/history/stats"),
};

export const recommendationApi = {
  list: (limit = 20) => request(`/recommendations${qs({ limit })}`),
  profile: () => request("/recommendations/profile"),
  moods: () => request("/recommendations/moods"),
  mood: (mood, limit = 20) => request("/recommendations/mood", { method: "POST", body: { mood, limit } }),
};

export const ingestionApi = {
  sources: () => request("/ingestion/sources"),
  jobs: () => request("/ingestion/jobs"),
  start: (source, limit) => request("/ingestion/jobs", { method: "POST", body: { source, limit } }),
  cancel: (id) => request(`/ingestion/jobs/${id}/cancel`, { method: "POST" }),
  errors: (id) => request(`/ingestion/jobs/${id}/errors?limit=50`),
  stats: () => request("/ingestion/stats"),
};
