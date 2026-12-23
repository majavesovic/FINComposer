import { useCallback, useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { playlistApi } from "../api/index.js";
import { usePlayer } from "../context/PlayerContext.jsx";
import Message from "../components/Message.jsx";
import TrackTable from "../components/TrackTable.jsx";
import Cover, { coverStyle } from "../components/Cover.jsx";
import { PlayIcon } from "../components/Icons.jsx";

export default function PlaylistDetailPage() {
  const { id } = useParams();
  const navigate = useNavigate();
  const { playQueue } = usePlayer();
  const [pl, setPl] = useState(null);
  const [edit, setEdit] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [confirmDelete, setConfirmDelete] = useState(false);

  const load = useCallback(async () => {
    try {
      const data = await playlistApi.get(id);
      setPl(data);
      setEdit({ name: data.name, description: data.description, is_public: data.is_public });
    } catch (err) {
      setError(err.message);
    }
  }, [id]);

  useEffect(() => {
    load();
  }, [load]);

  const guard = async (fn, success) => {
    setError(null);
    try {
      await fn();
      if (success) setNotice(success);
      await load();
    } catch (err) {
      setError(err.message);
    }
  };

  if (!pl) return <section><Message error={error} />{!error && <p className="muted">Učitavanje...</p>}</section>;

  const ids = pl.items.map((i) => i.track_id);
  const tracks = pl.items.map((i) => i.track ? { ...i.track, available: i.available } :
    { id: i.track_id, title: `Zapis #${i.track_id}`, artist: "—", available: false });

  const move = (from, to) => {
    const order = [...ids];
    const [x] = order.splice(from, 1);
    order.splice(to, 0, x);
    return guard(() => playlistApi.reorder(pl.id, order));
  };

  const onPlayAll = async () => {
    setError(null);
    try {
      const data = await playlistApi.play(pl.id);
      if (!data.tracks.length) setNotice(data.message || "Plejlista je prazna");
      else {
        setNotice(data.message);
        playQueue(data.tracks, 0);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const onDelete = async () => {
    try {
      await playlistApi.remove(pl.id);
      navigate("/playlists");
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <section>
      <div className="playlist-hero" style={{ "--hero": coverStyle(pl.name).color }}>
        <Cover seed={pl.name} size={200} radius={6} className="hero-cover" />
        <div className="hero-text">
          <Link to="/playlists" className="eyebrow link-muted">← {pl.is_public ? "Javna plejlista" : "Privatna plejlista"}</Link>
          <h1 data-testid="playlist-title" className="hero-title">{pl.name}</h1>
          {pl.description && <p className="muted">{pl.description}</p>}
          <p className="small"><b>{pl.owner_username}</b> · {pl.items.length} zapisa</p>
        </div>
      </div>
      <div className="toolbar action-bar">
        <button type="button" className="fab big" onClick={onPlayAll} aria-label="Pusti celu plejlistu">
          <PlayIcon size={26} />
        </button>
      </div>
      <Message error={error} success={!error ? notice : null} />
      {pl.is_owner && edit && (
        <form className="card inline-form" onSubmit={(e) => { e.preventDefault(); guard(() => playlistApi.update(pl.id, edit), "Izmene su sačuvane."); }}>
          <input aria-label="Naziv plejliste" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} required maxLength={100} />
          <input aria-label="Opis plejliste" value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} />
          <label className="checkbox">
            <input type="checkbox" checked={edit.is_public} onChange={(e) => setEdit({ ...edit, is_public: e.target.checked })} /> Javna
          </label>
          <button type="submit">Sačuvaj</button>
          {!confirmDelete ? (
            <button type="button" className="danger" onClick={() => setConfirmDelete(true)}>Obriši plejlistu</button>
          ) : (
            <button type="button" className="danger" onClick={onDelete}>Potvrdi brisanje</button>
          )}
        </form>
      )}
      {pl.items.length === 0 ? (
        <p className="muted">Plejlista je prazna. Dodajte zapise iz pretrage ili preporuka.</p>
      ) : (
        <TrackTable tracks={tracks} renderActions={pl.is_owner ? (t, i) => (
          <span className="row-actions">
            <button type="button" className="icon-btn" aria-label={`Pomeri gore ${t.title}`} disabled={i === 0} onClick={() => move(i, i - 1)}>↑</button>
            <button type="button" className="icon-btn" aria-label={`Pomeri dole ${t.title}`} disabled={i === ids.length - 1} onClick={() => move(i, i + 1)}>↓</button>
            <button type="button" className="icon-btn" aria-label={`Ukloni ${t.title}`} onClick={() => guard(() => playlistApi.removeTrack(pl.id, t.id), "Zapis je uklonjen.")}>✕</button>
          </span>
        ) : undefined} />
      )}
    </section>
  );
}
