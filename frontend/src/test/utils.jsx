import { render } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext.jsx";
import { PlayerProvider } from "../context/PlayerContext.jsx";
import PlayerBar from "../components/PlayerBar.jsx";

export function loginAs(user = { id: 1, username: "marko", role: "user", display_name: "Marko", email: "m@x.rs" }) {
  localStorage.setItem("fin_token", "test-token");
  localStorage.setItem("fin_user", JSON.stringify(user));
}

export function renderWithProviders(ui, { route = "/", path = "*" } = {}) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <PlayerProvider>
          <Routes>
            <Route path={path} element={ui} />
            <Route path="/login" element={<div>LOGIN STRANA</div>} />
          </Routes>
          <PlayerBar />
        </PlayerProvider>
      </AuthProvider>
    </MemoryRouter>
  );
}

export function mockFetch(handler) {
  global.fetch = vi.fn(async (url, opts = {}) => {
    const { status = 200, body = {} } = (await handler(url, opts)) || {};
    return {
      ok: status >= 200 && status < 300,
      status,
      json: async () => body,
    };
  });
  return global.fetch;
}

export const sampleTracks = [
  { id: 1, title: "Sunce", artist: "Ana", artists: ["Ana"], album: "Leto", genre: "Pop", duration: 125, year: 2020, available: true },
  { id: 2, title: "Kisa", artist: "Mika", artists: ["Mika"], album: "Jesen", genre: "Blues", duration: 200, year: 2010, available: true },
  { id: 3, title: "Vetar", artist: "Iva", artists: ["Iva"], album: null, genre: null, duration: null, year: null, available: true },
];
