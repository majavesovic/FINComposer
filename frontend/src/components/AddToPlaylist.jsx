import { useState } from "react";
import { playlistApi } from "../api/index.js";

export default function AddToPlaylist({ trackId, playlists, onDone }) {
  const [value, setValue] = useState("");
  const [busy, setBusy] = useState(false);
  if (!playlists || playlists.length === 0) return null;

  const onChange = async (e) => {
    const id = e.target.value;
    setValue(id);
    if (!id) return;
    setBusy(true);
    try {
      await playlistApi.addTrack(Number(id), trackId);
      const name = playlists.find((p) => String(p.id) === id)?.name;
      onDone?.({ ok: true, message: `Dodato u plejlistu "${name}"` });
    } catch (err) {
      onDone?.({ ok: false, message: err.message });
    } finally {
      setBusy(false);
      setValue("");
    }
  };

  return (
    <select aria-label={`Dodaj zapis ${trackId} u plejlistu`} value={value} onChange={onChange} disabled={busy}
      className="add-select">
      <option value="">+ Plejlista</option>
      {playlists.map((p) => (
        <option key={p.id} value={p.id}>{p.name}</option>
      ))}
    </select>
  );
}
