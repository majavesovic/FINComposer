import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../context/AuthContext.jsx";
import Message from "../components/Message.jsx";

export default function RegisterPage() {
  const { register } = useAuth();
  const navigate = useNavigate();
  const [form, setForm] = useState({ username: "", email: "", display_name: "", password: "", confirm: "" });
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);
  const set = (k) => (e) => setForm({ ...form, [k]: e.target.value });

  const onSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    if (form.password.length < 8) return setError("Lozinka mora imati najmanje 8 karaktera.");
    if (form.password !== form.confirm) return setError("Lozinke se ne poklapaju.");
    setBusy(true);
    try {
      await register({ username: form.username.trim(), email: form.email.trim(), password: form.password,
        display_name: form.display_name.trim() || undefined });
      navigate("/login", { state: { registered: true } });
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
        <h2>Registracija</h2>
        <Message error={error} />
        <label>Korisničko ime<input name="username" value={form.username} onChange={set("username")} required /></label>
        <label>Email<input name="email" type="email" value={form.email} onChange={set("email")} required /></label>
        <label>Ime za prikaz<input name="display_name" value={form.display_name} onChange={set("display_name")} /></label>
        <label>Lozinka<input name="password" type="password" value={form.password} onChange={set("password")} required /></label>
        <label>Ponovite lozinku<input name="confirm" type="password" value={form.confirm} onChange={set("confirm")} required /></label>
        <button type="submit" className="primary" disabled={busy}>Napravi nalog</button>
        <p className="muted">Već imate nalog? <Link to="/login">Prijavite se</Link></p>
      </form>
    </div>
  );
}
