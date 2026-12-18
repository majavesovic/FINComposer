import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { AuthProvider } from "../context/AuthContext.jsx";
import LoginPage from "./LoginPage.jsx";
import RegisterPage from "./RegisterPage.jsx";
import { loginAs, mockFetch } from "../test/utils.jsx";

function renderAt(route) {
  return render(
    <MemoryRouter initialEntries={[route]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route path="/" element={<div>POČETNA</div>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>
  );
}

describe("LoginPage", () => {
  it("uspešna prijava vodi na pocetnu", async () => {
    mockFetch(() => ({ body: { access_token: "t", user: { username: "marko", role: "user" } } }));
    renderAt("/login");
    await userEvent.type(screen.getByLabelText(/Korisničko ime/), "marko");
    await userEvent.type(screen.getByLabelText("Lozinka"), "lozinka123");
    await userEvent.click(screen.getByRole("button", { name: "Prijavi se" }));
    expect(await screen.findByText("POČETNA")).toBeInTheDocument();
  });

  it("prikazuje gresku za pogresnu lozinku", async () => {
    mockFetch(() => ({ status: 401, body: { detail: "Pogrešno korisničko ime ili lozinka" } }));
    renderAt("/login");
    await userEvent.type(screen.getByLabelText(/Korisničko ime/), "marko");
    await userEvent.type(screen.getByLabelText("Lozinka"), "x");
    await userEvent.click(screen.getByRole("button", { name: "Prijavi se" }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Pogrešno korisničko ime ili lozinka");
  });

  it("prijavljen korisnik se preusmerava", () => {
    loginAs();
    renderAt("/login");
    expect(screen.getByText("POČETNA")).toBeInTheDocument();
  });
});

describe("RegisterPage", () => {
  it("validira lozinke na klijentu", async () => {
    mockFetch(() => ({ status: 201, body: {} }));
    renderAt("/register");
    await userEvent.type(screen.getByLabelText("Korisničko ime"), "novi");
    await userEvent.type(screen.getByLabelText("Email"), "novi@test.rs");
    await userEvent.type(screen.getByLabelText("Lozinka"), "kratka");
    await userEvent.type(screen.getByLabelText("Ponovite lozinku"), "kratka");
    await userEvent.click(screen.getByRole("button", { name: "Napravi nalog" }));
    expect(screen.getByRole("alert")).toHaveTextContent("najmanje 8");
    await userEvent.clear(screen.getByLabelText("Lozinka"));
    await userEvent.type(screen.getByLabelText("Lozinka"), "dugacka123");
    await userEvent.click(screen.getByRole("button", { name: "Napravi nalog" }));
    expect(screen.getByRole("alert")).toHaveTextContent("ne poklapaju");
  });

  it("uspešna registracija vodi na prijavu sa porukom", async () => {
    const f = mockFetch(() => ({ status: 201, body: { id: 1 } }));
    renderAt("/register");
    await userEvent.type(screen.getByLabelText("Korisničko ime"), "novi");
    await userEvent.type(screen.getByLabelText("Email"), "novi@test.rs");
    await userEvent.type(screen.getByLabelText("Ime za prikaz"), "Novi");
    await userEvent.type(screen.getByLabelText("Lozinka"), "dugacka123");
    await userEvent.type(screen.getByLabelText("Ponovite lozinku"), "dugacka123");
    await userEvent.click(screen.getByRole("button", { name: "Napravi nalog" }));
    expect(await screen.findByText("Nalog je kreiran. Prijavite se.")).toBeInTheDocument();
    expect(JSON.parse(f.mock.calls[0][1].body)).toMatchObject({ username: "novi", display_name: "Novi" });
  });

  it("prikazuje gresku servera", async () => {
    mockFetch(() => ({ status: 409, body: { detail: "Korisničko ime ili email su već zauzeti" } }));
    renderAt("/register");
    await userEvent.type(screen.getByLabelText("Korisničko ime"), "novi");
    await userEvent.type(screen.getByLabelText("Email"), "novi@test.rs");
    await userEvent.type(screen.getByLabelText("Lozinka"), "dugacka123");
    await userEvent.type(screen.getByLabelText("Ponovite lozinku"), "dugacka123");
    await userEvent.click(screen.getByRole("button", { name: "Napravi nalog" }));
    await waitFor(() => expect(screen.getByRole("alert")).toHaveTextContent("zauzeti"));
  });
});
