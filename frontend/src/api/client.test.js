import { ApiError, errorMessage, getToken, request, setToken, setUnauthorizedHandler, streamUrl } from "./client.js";
import { mockFetch } from "../test/utils.jsx";

describe("api client", () => {
  it("salje JWT i parsira JSON", async () => {
    setToken("abc");
    const f = mockFetch(() => ({ body: { ok: 1 } }));
    expect(await request("/x", { method: "POST", body: { a: 1 } })).toEqual({ ok: 1 });
    const [url, opts] = f.mock.calls[0];
    expect(url).toBe("/api/x");
    expect(opts.headers.Authorization).toBe("Bearer abc");
    expect(opts.headers["Content-Type"]).toBe("application/json");
    expect(opts.body).toBe('{"a":1}');
  });

  it("ne salje token kada auth=false i vraca null za 204", async () => {
    setToken("abc");
    const f = mockFetch(() => ({ status: 204 }));
    expect(await request("/y", { auth: false })).toBeNull();
    expect(f.mock.calls[0][1].headers.Authorization).toBeUndefined();
  });

  it("baca ApiError sa porukom servera", async () => {
    mockFetch(() => ({ status: 409, body: { detail: "Zapis je već u plejlisti" } }));
    await expect(request("/z")).rejects.toMatchObject({ status: 409, message: "Zapis je već u plejlisti" });
  });

  it("poziva handler na 401 kada je korisnik bio prijavljen", async () => {
    setToken("old");
    const handler = vi.fn();
    setUnauthorizedHandler(handler);
    mockFetch(() => ({ status: 401, body: { detail: "Sesija nije aktivna" } }));
    await expect(request("/me")).rejects.toBeInstanceOf(ApiError);
    expect(handler).toHaveBeenCalled();
    setUnauthorizedHandler(null);
  });

  it("prijavljuje mreznu gresku", async () => {
    global.fetch = vi.fn(() => Promise.reject(new Error("offline")));
    await expect(request("/x")).rejects.toMatchObject({ status: 0 });
  });

  it("podnosi odgovor bez JSON tela", async () => {
    global.fetch = vi.fn(async () => ({ ok: false, status: 503, json: async () => { throw new Error("x"); } }));
    await expect(request("/x")).rejects.toMatchObject({ message: "Servis trenutno nije dostupan" });
  });

  it("formatira razlicite oblike grešaka", () => {
    expect(errorMessage({ detail: [{ msg: "a" }, { msg: "b" }] }, 422)).toBe("a; b");
    expect(errorMessage({ detail: { message: "nije prepoznato" } }, 422)).toBe("nije prepoznato");
    expect(errorMessage(null, 500)).toBe("Greška (500)");
    expect(errorMessage({ detail: [{ loc: 1 }] }, 422)).toBe('{"loc":1}');
  });

  it("pravi URL za strim sa tokenom", () => {
    setToken("t k");
    expect(streamUrl(5)).toBe("/api/catalog/tracks/5/stream?token=t%20k");
    setToken(null);
    expect(getToken()).toBeNull();
    expect(streamUrl(5)).toBe("/api/catalog/tracks/5/stream?token=");
  });
});
