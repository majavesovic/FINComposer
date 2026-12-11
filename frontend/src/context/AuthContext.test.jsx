import { act, render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AuthProvider, useAuth } from "./AuthContext.jsx";
import { request } from "../api/client.js";
import { mockFetch } from "../test/utils.jsx";

function Probe() {
  const a = useAuth();
  return (
    <div>
      <span data-testid="state">{a.isAuthenticated ? `in:${a.user?.username}:${a.isAdmin}` : "out"}</span>
      <span data-testid="expired">{String(a.sessionExpired)}</span>
      <button onClick={() => a.login("marko", "lozinka123")}>login</button>
      <button onClick={() => a.logout()}>logout</button>
      <button onClick={() => a.refreshUser()}>refresh</button>
      <button onClick={() => request("/auth/me").catch(() => {})}>call</button>
    </div>
  );
}

describe("AuthContext", () => {
  it("prijava, osvezavanje i odjava", async () => {
    mockFetch((url) => {
      if (url.endsWith("/auth/login")) return { body: { access_token: "tok", user: { username: "marko", role: "admin" } } };
      if (url.endsWith("/auth/me")) return { body: { username: "marko2", role: "user" } };
      return { status: 204 };
    });
    render(<AuthProvider><Probe /></AuthProvider>);
    expect(screen.getByTestId("state")).toHaveTextContent("out");
    await userEvent.click(screen.getByText("login"));
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("in:marko:true"));
    expect(localStorage.getItem("fin_token")).toBe("tok");
    await userEvent.click(screen.getByText("refresh"));
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("in:marko2:false"));
    await userEvent.click(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("out"));
    expect(localStorage.getItem("fin_token")).toBeNull();
  });

  it("odjavljuje lokalno i kada server vrati gresku", async () => {
    localStorage.setItem("fin_token", "x");
    localStorage.setItem("fin_user", "{bad json");
    mockFetch(() => ({ status: 500, body: {} }));
    render(<AuthProvider><Probe /></AuthProvider>);
    await userEvent.click(screen.getByText("logout"));
    await waitFor(() => expect(screen.getByTestId("state")).toHaveTextContent("out"));
  });

  it("istekla sesija (401) automatski odjavljuje korisnika", async () => {
    localStorage.setItem("fin_token", "x");
    localStorage.setItem("fin_user", JSON.stringify({ username: "a" }));
    mockFetch(() => ({ status: 401, body: { detail: "Sesija nije aktivna" } }));
    render(<AuthProvider><Probe /></AuthProvider>);
    await userEvent.click(screen.getByText("call"));
    await waitFor(() => expect(screen.getByTestId("expired")).toHaveTextContent("true"));
    expect(screen.getByTestId("state")).toHaveTextContent("out");
  });

  it("useAuth van providera baca gresku", () => {
    const spy = vi.spyOn(console, "error").mockImplementation(() => {});
    expect(() => render(<Probe />)).toThrow();
    spy.mockRestore();
  });
});
