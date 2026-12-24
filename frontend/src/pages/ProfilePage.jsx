import { useEffect, useState } from "react";
import { authApi, recommendationApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import Message from "../components/Message.jsx";

export default function ProfilePage() {
  const { user, setUser } = useAuth();
  const [form, setForm] = useState({ display_name: user?.display_name || "", email: user?.email || "" });
  const [pw, setPw] = useState({ current: "", next: "" });
  const [taste, setTaste] = useState(null);
  const [msg, setMsg] = useState({});

  useEffect(() => {
    authApi.me().then((me) => {
      setUser(me);
      setForm({ display_name: me.display_name, email: me.email });
    }).catch(() => {});
    recommendationApi.profile().then(setTaste).catch(() => {});
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const saveProfile = async (e) => {
    e.preventDefault();
    try {
      setUser(await authApi.updateMe(form));
      setMsg({ success: "Profil je sačuvan." });
    } catch (err) {
      setMsg({ error: err.message });
    }
  };

  const changePassword = async (e) => {
    e.preventDefault();
    if (pw.next.length < 8) return setMsg({ error: "Nova lozinka mora imati najmanje 8 karaktera." });
    try {
      await authApi.changePassword(pw.current, pw.next);
      setPw({ current: "", next: "" });
      setMsg({ success: "Lozinka je promenjena. Ostale sesije su odjavljene." });
    } catch (err) {
      setMsg({ error: err.message });
    }
  };

  return (
    <section>
      <div className="hero hero-profile profile-hero">
        <span className="avatar big">{(user?.display_name || user?.username || "?").slice(0, 1).toUpperCase()}</span>
        <div>
          <p className="eyebrow">Profil</p>
          <h1>{user?.display_name || user?.username}</h1>
          <p className="muted">Korisničko ime: <b>{user?.username}</b> · uloga: {user?.role}</p>
        </div>
      </div>
      <Message error={msg.error} success={msg.success} />
      <div className="grid two">
        <form className="card" onSubmit={saveProfile}>
          <h2>Lični podaci</h2>
          <label>Ime za prikaz<input value={form.display_name} onChange={(e) => setForm({ ...form, display_name: e.target.value })} /></label>
          <label>Email<input type="email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></label>
          <button type="submit" className="primary">Sačuvaj</button>
        </form>
        <form className="card" onSubmit={changePassword}>
          <h2>Promena lozinke</h2>
          <label>Trenutna lozinka<input type="password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} required /></label>
          <label>Nova lozinka<input type="password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} required /></label>
          <button type="submit">Promeni lozinku</button>
        </form>
      </div>
      {taste && (
        <div className="card">
          <h2>Vaš muzički profil</h2>
          <p className="muted">Započeto: {taste.tracks_started} · odslušano: {taste.tracks_completed} · preskočeno: {taste.tracks_skipped}</p>
          {taste.genres.length === 0 ? <p className="muted">Još nema podataka - slušajte muziku da bi preporuke postale lične.</p> : (
            <ul className="taste">
              {taste.genres.slice(0, 8).map((g) => <li key={g.genre}>{g.genre}: <b>{g.score}</b></li>)}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
