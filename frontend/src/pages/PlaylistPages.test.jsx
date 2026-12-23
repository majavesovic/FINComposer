import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import PlaylistsPage from "./PlaylistsPage.jsx";
import PlaylistDetailPage from "./PlaylistDetailPage.jsx";
import { loginAs, mockFetch, renderWithProviders, sampleTracks } from "../test/utils.jsx";

const mine = [{ id: 1, name: "Leto", track_count: 2, is_public: false, owner_username: "marko", description: "opis" }];
const pub = [{ id: 2, name: "Javna", track_count: 1, is_public: true, owner_username: "ana", description: "" }];

describe("PlaylistsPage", () => {
  beforeEach(() => loginAs());

  it("prikazuje moje i javne plejliste i kreira novu", async () => {
    const created = [];
    const f = mockFetch((url, opts) => {
      if (url === "/api/playlists" && opts.method === "POST") {
        created.push(JSON.parse(opts.body));
        return { status: 201, body: { id: 3, name: "Nova" } };
      }
      if (url.startsWith("/api/playlists/public")) return { body: pub };
      if (url === "/api/playlists") return { body: mine };
      return { body: {} };
    });
    renderWithProviders(<PlaylistsPage />);
    expect(await screen.findByText("Leto")).toBeInTheDocument();
    expect(screen.getByText("opis")).toBeInTheDocument();
    await userEvent.click(screen.getByText("Javne (1)"));
    expect(screen.getByRole("link", { name: "Javna" })).toBeInTheDocument();
    expect(screen.getByText(/ana/)).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Naziv nove plejliste"), "Nova");
    await userEvent.type(screen.getByLabelText("Opis"), "d");
    await userEvent.click(screen.getByRole("checkbox"));
    await userEvent.click(screen.getByRole("button", { name: "Napravi plejlistu" }));
    expect(await screen.findByRole("status")).toHaveTextContent('Plejlista "Nova" je kreirana.');
    expect(created[0]).toEqual({ name: "Nova", description: "d", is_public: true });
    expect(f).toHaveBeenCalled();
  });

  it("pusta plejlistu i obradjuje praznu", async () => {
    let empty = true;
    mockFetch((url) => {
      if (url.endsWith("/play")) return { body: empty ? { tracks: [], message: "Plejlista je prazna" } : { tracks: sampleTracks, message: null } };
      if (url.startsWith("/api/playlists/public")) return { body: [] };
      return { body: mine };
    });
    renderWithProviders(<PlaylistsPage />);
    await userEvent.click(await screen.findByLabelText("Pusti plejlistu Leto"));
    expect(await screen.findByRole("status")).toHaveTextContent("Plejlista je prazna");
    empty = false;
    await userEvent.click(screen.getByLabelText("Pusti plejlistu Leto"));
    await waitFor(() => expect(screen.getByTestId("player-title")).toHaveTextContent("Sunce"));
  });

  it("prikazuje greške", async () => {
    mockFetch(() => ({ status: 500, body: { detail: "Pukao server" } }));
    renderWithProviders(<PlaylistsPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Pukao server");
    expect(screen.getByText("Još nemate plejlista.")).toBeInTheDocument();
  });
});

function detail(overrides = {}) {
  return {
    id: 1, name: "Leto", description: "opis", is_public: false, owner_username: "marko", is_owner: true,
    items: sampleTracks.map((t, i) => ({ position: i, track_id: t.id, track: t, available: true })),
    ...overrides,
  };
}

describe("PlaylistDetailPage", () => {
  beforeEach(() => loginAs());

  it("menja redosled, uklanja zapis i cuva izmene", async () => {
    const calls = [];
    mockFetch((url, opts) => {
      calls.push(`${opts.method || "GET"} ${url}${opts.body ? ` ${opts.body}` : ""}`);
      if (url === "/api/playlists/1" && (!opts.method || opts.method === "GET")) return { body: detail() };
      if (opts.method === "DELETE") return { status: 204 };
      return { body: { id: 1 } };
    });
    renderWithProviders(<PlaylistDetailPage />, { route: "/playlists/1", path: "/playlists/:id" });
    expect(await screen.findByTestId("playlist-title")).toHaveTextContent("Leto");
    await userEvent.click(screen.getByLabelText("Pomeri dole Sunce"));
    await waitFor(() => expect(calls).toContain('PUT /api/playlists/1/tracks/order {"track_ids":[2,1,3]}'));
    await userEvent.click(screen.getByLabelText("Pomeri gore Vetar"));
    await waitFor(() => expect(calls).toContain('PUT /api/playlists/1/tracks/order {"track_ids":[1,3,2]}'));
    await userEvent.click(screen.getByLabelText("Ukloni Kisa"));
    await waitFor(() => expect(calls).toContain("DELETE /api/playlists/1/tracks/2"));
    expect(await screen.findByRole("status")).toHaveTextContent("Zapis je uklonjen.");
    await userEvent.clear(screen.getByLabelText("Naziv plejliste"));
    await userEvent.type(screen.getByLabelText("Naziv plejliste"), "Jesen");
    await userEvent.click(screen.getByRole("button", { name: "Sačuvaj" }));
    await waitFor(() => expect(calls.some((c) => c.startsWith('PUT /api/playlists/1 {"name":"Jesen"'))).toBe(true));
  });

  it("brisanje uz potvrdu i pustanje cele plejliste", async () => {
    const calls = [];
    mockFetch((url, opts) => {
      calls.push(`${opts.method || "GET"} ${url}`);
      if (url.endsWith("/play")) return { body: { tracks: sampleTracks.slice(0, 2), message: "1 zapis(a) trenutno nije dostupno" } };
      if (opts.method === "DELETE") return { status: 204 };
      return { body: detail({ items: [...detail().items, { position: 3, track_id: 99, track: null, available: false }] }) };
    });
    renderWithProviders(<PlaylistDetailPage />, { route: "/playlists/1", path: "/playlists/:id" });
    expect(await screen.findByText("Zapis #99")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Pusti celu plejlistu"));
    await waitFor(() => expect(screen.getByTestId("player-title")).toHaveTextContent("Sunce"));
    expect(screen.getByRole("status")).toHaveTextContent("nije dostupno");
    await userEvent.click(screen.getByText("Obriši plejlistu"));
    await userEvent.click(screen.getByText("Potvrdi brisanje"));
    await waitFor(() => expect(calls).toContain("DELETE /api/playlists/1"));
  });

  it("tuđa javna plejlista je samo za citanje; prazna plejlista", async () => {
    mockFetch((url) => (url.endsWith("/play") ? { body: { tracks: [], message: "Plejlista je prazna" } }
      : { body: detail({ is_owner: false, items: [], is_public: true }) }));
    renderWithProviders(<PlaylistDetailPage />, { route: "/playlists/1", path: "/playlists/:id" });
    expect(await screen.findByText(/Plejlista je prazna. Dodajte/)).toBeInTheDocument();
    expect(screen.queryByLabelText("Naziv plejliste")).not.toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Pusti celu plejlistu"));
    expect(await screen.findByRole("status")).toHaveTextContent("Plejlista je prazna");
  });

  it("privatna tuđa plejlista - poruka o grešci", async () => {
    mockFetch(() => ({ status: 403, body: { detail: "Plejlista je privatna" } }));
    renderWithProviders(<PlaylistDetailPage />, { route: "/playlists/1", path: "/playlists/:id" });
    expect(await screen.findByRole("alert")).toHaveTextContent("Plejlista je privatna");
  });
});
