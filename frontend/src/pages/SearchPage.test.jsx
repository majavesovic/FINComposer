import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import SearchPage from "./SearchPage.jsx";
import { loginAs, mockFetch, renderWithProviders, sampleTracks } from "../test/utils.jsx";

function api(searchBody) {
  return mockFetch((url) => {
    if (url.startsWith("/api/catalog/genres")) return { body: [{ name: "Pop", count: 2 }] };
    if (url.startsWith("/api/playlists")) return { body: [{ id: 5, name: "Moja" }] };
    if (url.startsWith("/api/catalog/search")) return { body: searchBody(url) };
    return { body: {} };
  });
}

describe("SearchPage", () => {
  beforeEach(() => loginAs());

  it("ucitava katalog, pretrazuje po polju i žanru i paginira", async () => {
    const f = api((url) => ({ items: sampleTracks, total: 45, page: url.includes("page=2") ? 2 : 1, pages: 3,
      page_size: 20 }));
    renderWithProviders(<SearchPage />);
    expect(await screen.findByText("Sunce")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "Pop (2)" })).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText("Pojam za pretragu"), "sunce");
    await userEvent.selectOptions(screen.getByLabelText("Polje pretrage"), "title");
    await userEvent.selectOptions(screen.getByLabelText("Žanr"), "Pop");
    await userEvent.click(screen.getByRole("button", { name: "Traži" }));
    await waitFor(() => expect(f.mock.calls.some(([u]) => u.includes("q=sunce&field=title&genre=Pop&page=1"))).toBe(true));
    await userEvent.click(screen.getByText("Sledeća →"));
    await waitFor(() => expect(screen.getByTestId("page-info")).toHaveTextContent("Strana 2 od 3"));
  });

  it("pustanje iz rezultata pokrece plejer", async () => {
    api(() => ({ items: sampleTracks, total: 3, page: 1, pages: 1, page_size: 20 }));
    renderWithProviders(<SearchPage />);
    await userEvent.click(await screen.findByLabelText("Pusti Kisa"));
    expect(screen.queryByText("Ništa se ne reprodukuje")).not.toBeInTheDocument();
  });

  it("dodaje u plejlistu i prikazuje poruku", async () => {
    mockFetch((url, opts) => {
      if (url.startsWith("/api/catalog/genres")) return { body: [] };
      if (url === "/api/playlists" && (!opts.method || opts.method === "GET")) return { body: [{ id: 5, name: "Moja" }] };
      if (url.startsWith("/api/playlists/5/tracks")) return { status: 201, body: {} };
      return { body: { items: sampleTracks, total: 3, page: 1, pages: 1 } };
    });
    renderWithProviders(<SearchPage />);
    await userEvent.selectOptions(await screen.findByLabelText("Dodaj zapis 1 u plejlistu"), "5");
    expect(await screen.findByRole("status")).toHaveTextContent('Dodato u plejlistu "Moja"');
  });

  it("prikazuje prazan rezultat i gresku", async () => {
    api(() => ({ items: [], total: 0, page: 1, pages: 1 }));
    renderWithProviders(<SearchPage />);
    expect(await screen.findByText("Nema rezultata za zadatu pretragu.")).toBeInTheDocument();
  });

  it("prikazuje gresku servisa", async () => {
    mockFetch((url) => (url.startsWith("/api/catalog/search") ? { status: 503, body: {} } : { body: [] }));
    renderWithProviders(<SearchPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("Servis trenutno nije dostupan");
  });
});
