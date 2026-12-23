import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { playlistApi } from "../api/index.js";
import { usePlayer } from "../context/PlayerContext.jsx";
import Message from "../components/Message.jsx";
import Cover from "../components/Cover.jsx";
import { PlayIcon } from "../components/Icons.jsx";

export default function PlaylistsPage() {
  const { playQueue } = usePlayer();
  const [tab, setTab] = useState("mine");
  const [mine, setMine] = useState([]);
  const [publicLists, setPublicLists] = useState([]);
  const [form, setForm] = useState({ name: "", description: "", is_public: false });
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const load = async () => {
    try {
      const [m, p] = await Promise.all([playlistApi.mine(), playlistApi.public()]);
      setMine(m);
      setPublicLists(p);
    } catch (err) {
      setError(err.message);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const onCreate = async (e) => {
    e.preventDefault();
    setError(null);
    try {
      const p = await playlistApi.create({ ...form, name: form.name.trim() });
      setForm({ name: "", description: "", is_public: false });
      setNotice(`Plejlista "${p.name}" je kreirana.`);
      load();
    } catch (err) {
      setError(err.message);
    }
  };

  const onPlay = async (id) => {
    setError(null);
    try {
      const data = await playlistApi.play(id);
      if (!data.tracks.length) setNotice(data.message || "Plejlista je prazna");
      else {
        if (data.message) setNotice(data.message);
        playQueue(data.tracks, 0);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const list = tab === "mine" ? mine : publicLists;
  return (
    <section>
      <div className="hero hero-library">
        <p className="eyebrow">Vaša biblioteka</p>
        <h1>Plejliste</h1>
      </div>
      <form className="card inline-form" onSubmit={onCreate}>
        <input aria-label="Naziv nove plejliste" placeholder="Naziv nove plejliste" value={form.name}
          onChange={(e) => setForm({ ...form, name: e.target.value })} required maxLength={100} />
        <input aria-label="Opis" placeholder="Opis (opciono)" value={form.description}
          onChange={(e) => setForm({ ...form, description: e.target.value })} />
        <label className="checkbox">
          <input type="checkbox" checked={form.is_public} onChange={(e) => setForm({ ...form, is_public: e.target.checked })} />
          Javna
        </label>
        <button type="submit" className="primary">Napravi plejlistu</button>
      </form>
      <Message error={error} success={!error ? notice : null} />
      <div className="tabs">
        <button type="button" className={tab === "mine" ? "active" : ""} onClick={() => setTab("mine")}>Moje ({mine.length})</button>
        <button type="button" className={tab === "public" ? "active" : ""} onClick={() => setTab("public")}>Javne ({publicLists.length})</button>
      </div>
      {list.length === 0 && <p className="muted">{tab === "mine" ? "Još nemate plejlista." : "Nema javnih plejlisti."}</p>}
      <div className="grid">
        {list.map((p) => (
          <div className="playlist-card" key={p.id} data-testid="playlist-card">
            <div className="card-cover">
              <Cover seed={p.name} size="100%" radius={6} className="cover-fill" />
              <button type="button" className="fab" onClick={() => onPlay(p.id)} aria-label={`Pusti plejlistu ${p.name}`}>
                <PlayIcon size={22} />
              </button>
            </div>
            <Link to={`/playlists/${p.id}`} className="playlist-name">{p.name}</Link>
            <div className="muted small">{p.track_count} zapisa · {p.is_public ? "javna" : "privatna"}
              {tab === "public" && ` · ${p.owner_username}`}</div>
            {p.description && <p className="muted small clamp">{p.description}</p>}
          </div>
        ))}
      </div>
    </section>
  );
}
