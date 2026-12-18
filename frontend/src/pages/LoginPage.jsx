import { useState } from "react";
import { Link, Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import Message from "../components/Message.jsx";

export default function LoginPage() {
  const { login, isAuthenticated, sessionExpired } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  if (isAuthenticated) return <Navigate to="/" replace />;

  const onSubmit = async (e) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await login(username.trim(), password);
      navigate(location.state?.from || "/", { replace: true });
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="auth-page">
      <form className="card auth-card" onSubmit={onSubmit}>
        <h1 className="auth-logo"><span className="logo-dot">♪</span> FINComposer</h1>
        <h2>Prijava</h2>
        {sessionExpired && <Message>Sesija je istekla ili ste odjavljeni. Prijavite se ponovo.</Message>}
        {location.state?.registered && <Message success="Nalog je kreiran. Prijavite se." />}
        <Message error={error} />
        <label>Korisničko ime ili email
          <input name="username" value={username} onChange={(e) => setUsername(e.target.value)} required autoFocus />
        </label>
        <label>Lozinka
          <input name="password" type="password" value={password} onChange={(e) => setPassword(e.target.value)} required />
        </label>
        <button type="submit" className="primary" disabled={busy}>{busy ? "Prijava..." : "Prijavi se"}</button>
        <p className="muted">Nemate nalog? <Link to="/register">Registrujte se</Link></p>
      </form>
    </div>
  );
}
