import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import HistoryPage from "./HistoryPage.jsx";
import ProfilePage from "./ProfilePage.jsx";
import AdminPage from "./AdminPage.jsx";
import { loginAs, mockFetch, renderWithProviders } from "../test/utils.jsx";

describe("HistoryPage", () => {
  beforeEach(() => loginAs());

  it("prikazuje statistiku i događaje", async () => {
    const f = mockFetch((url) => {
      if (url.startsWith("/api/history/stats")) return { body: { started: 3, completed_listens: 2, skipped: 1, unique_tracks: 2 } };
      return { body: { items: [
        { id: 1, track_id: 1, event_type: "completed", counts_as_listen: true, position_sec: 200, duration_sec: 200,
          created_at: "2026-01-01T10:00:00Z", track: { title: "Sunce", artist: "Ana" } },
        { id: 2, track_id: 7, event_type: "completed", counts_as_listen: false, position_sec: 5, duration_sec: 200,
          created_at: "2026-01-01T10:00:00Z", track: null },
        { id: 3, track_id: 1, event_type: "skipped", counts_as_listen: false, position_sec: 5, duration_sec: 200 },
      ], total: 3, page: 1, pages: 1 } };
    });
    renderWithProviders(<HistoryPage />);
    expect(await screen.findByTestId("completed-count")).toHaveTextContent("2");
    expect(screen.getAllByText("Sunce — Ana")).toHaveLength(1);
    expect(screen.getByText("#7")).toBeInTheDocument();
    expect(screen.getByText("(prekratko)")).toBeInTheDocument();
    expect(screen.getByText("Preskočeno")).toBeInTheDocument();
    await userEvent.click(screen.getByLabelText("Samo stvarna slušanja"));
    await waitFor(() => expect(f.mock.calls.some(([u]) => u.includes("only_listens=true"))).toBe(true));
  });

  it("prazna istorija i greška", async () => {
    mockFetch((url) => (url.startsWith("/api/history/stats") ? { body: { started: 0, completed_listens: 0, skipped: 0, unique_tracks: 0 } }
      : { body: { items: [], total: 0, page: 1, pages: 1 } }));
    renderWithProviders(<HistoryPage />);
    expect(await screen.findByText(/Istorija je prazna/)).toBeInTheDocument();
  });

  it("greška", async () => {
    mockFetch(() => ({ status: 503, body: {} }));
    renderWithProviders(<HistoryPage />);
    expect(await screen.findByRole("alert")).toBeInTheDocument();
  });
});

describe("ProfilePage", () => {
  beforeEach(() => loginAs());

  it("cuva lične podatke i menja lozinku", async () => {
    const calls = [];
    mockFetch((url, opts) => {
      calls.push(`${opts.method || "GET"} ${url}`);
      if (url === "/api/auth/me" && opts.method === "PUT") return { body: { username: "marko", display_name: "Novo", email: "n@x.rs", role: "user" } };
      if (url === "/api/auth/me") return { body: { username: "marko", display_name: "Marko", email: "m@x.rs", role: "user" } };
      if (url === "/api/auth/me/password") return { status: 204 };
      return { body: { tracks_started: 1, tracks_completed: 1, tracks_skipped: 0, genres: [{ genre: "Pop", score: 1 }] } };
    });
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByText(/Pop:/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Ime za prikaz"));
    await userEvent.type(screen.getByLabelText("Ime za prikaz"), "Novo");
    await userEvent.click(screen.getByRole("button", { name: "Sačuvaj" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Profil je sačuvan.");
    await userEvent.type(screen.getByLabelText("Trenutna lozinka"), "staralozinka");
    await userEvent.type(screen.getByLabelText("Nova lozinka"), "kratka");
    await userEvent.click(screen.getByRole("button", { name: "Promeni lozinku" }));
    expect(screen.getByRole("alert")).toHaveTextContent("najmanje 8");
    await userEvent.type(screen.getByLabelText("Nova lozinka"), "dodatno");
    await userEvent.click(screen.getByRole("button", { name: "Promeni lozinku" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Lozinka je promenjena");
    expect(calls).toContain("PUT /api/auth/me/password");
  });

  it("prikazuje greške i prazan profil ukusa", async () => {
    mockFetch((url, opts) => {
      if (url === "/api/auth/me" && opts.method === "PUT") return { status: 409, body: { detail: "Email je već zauzet" } };
      if (url === "/api/auth/me/password") return { status: 400, body: { detail: "Trenutna lozinka nije ispravna" } };
      if (url === "/api/auth/me") return { body: { username: "marko", display_name: "M", email: "m@x.rs" } };
      return { body: { tracks_started: 0, tracks_completed: 0, tracks_skipped: 0, genres: [] } };
    });
    renderWithProviders(<ProfilePage />);
    expect(await screen.findByText(/Još nema podataka/)).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Sačuvaj" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Email je već zauzet");
    await userEvent.type(screen.getByLabelText("Trenutna lozinka"), "pogresna1");
    await userEvent.type(screen.getByLabelText("Nova lozinka"), "novalozinka1");
    await userEvent.click(screen.getByRole("button", { name: "Promeni lozinku" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("Trenutna lozinka nije ispravna"));
  });
});

describe("AdminPage", () => {
  beforeEach(() => loginAs({ id: 1, username: "admin", role: "admin" }));

  it("prikazuje stanje arhive, pokrece posao i prikazuje greške", async () => {
    const calls = [];
    let jobs = [{ id: 1, source: "demo", status: "completed", ingested: 10, already_present: 0, duplicates: 1, skipped: 0, failed: 2 }];
    mockFetch((url, opts) => {
      calls.push(`${opts.method || "GET"} ${url}`);
      if (url === "/api/catalog/stats") return { body: { tracks: 10, target: 10000, target_progress: 0.1, artists: 3, albums: 2, genres: 4, total_bytes: 2048 } };
      if (url === "/api/ingestion/stats") return { body: { records_by_status: { published: 10 }, errors_total: 2 } };
      if (url === "/api/ingestion/sources") return { body: [{ name: "demo", available: true }, { name: "jamendo", available: false, message: "nema ključa" }] };
      if (url === "/api/ingestion/jobs" && opts.method === "POST") {
        jobs = [{ id: 2, source: "demo", status: "running", ingested: 0, already_present: 0, duplicates: 0, skipped: 0, failed: 0 }, ...jobs];
        return { status: 202, body: { id: 2, source: "demo" } };
      }
      if (url === "/api/ingestion/jobs") return { body: jobs };
      if (url.includes("/errors")) return { body: [{ stage: "download", source_id: "demo-49", message: "404" }] };
      if (url.includes("/cancel")) return { body: {} };
      return { body: {} };
    });
    renderWithProviders(<AdminPage />);
    expect(await screen.findByTestId("catalog-tracks")).toHaveTextContent("10");
    expect(screen.getByText("2.0 KB")).toBeInTheDocument();
    expect(screen.getByRole("option", { name: /jamendo \(nedostupno: nema ključa\)/ })).toBeDisabled();
    await userEvent.click(screen.getByRole("button", { name: "Greške" }));
    expect(await screen.findByText(/demo-49/)).toBeInTheDocument();
    await userEvent.clear(screen.getByLabelText("Broj zapisa"));
    await userEvent.type(screen.getByLabelText("Broj zapisa"), "50");
    await userEvent.click(screen.getByRole("button", { name: "Pokreni ingestion" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Pokrenut posao #2");
    await userEvent.click(await screen.findByText("Otkaži"));
    await waitFor(() => expect(calls).toContain("POST /api/ingestion/jobs/2/cancel"));
  });

  it("prikazuje gresku", async () => {
    mockFetch(() => ({ status: 403, body: { detail: "Potrebna su administratorska prava" } }));
    renderWithProviders(<AdminPage />);
    expect(await screen.findByRole("alert")).toHaveTextContent("administratorska");
  });
});
