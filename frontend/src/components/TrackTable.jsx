import { usePlayer } from "../context/PlayerContext.jsx";
import { formatDuration } from "../utils/format.js";
import AddToPlaylist from "./AddToPlaylist.jsx";
import Cover from "./Cover.jsx";
import { ClockIcon, PauseIcon, PlayIcon } from "./Icons.jsx";

/** Lista zapisa u Spotify stilu: omot sa dugmetom za pustanje, naslov i izvodjac, album, zanr, trajanje. */
export default function TrackTable({ tracks, playlists, onAdded, renderActions, reasons }) {
  const { playQueue, current, isPlaying, toggle } = usePlayer();
  if (!tracks || tracks.length === 0) return null;
  return (
    <table className="tracks">
      <thead>
        <tr>
          <th aria-label="Pusti" className="col-cover" />
          <th>Naslov</th>
          <th className="col-album">Album</th>
          <th className="col-genre">Žanr</th>
          <th className="col-time" aria-label="Trajanje"><ClockIcon size={16} /></th>
          <th aria-label="Akcije" />
        </tr>
      </thead>
      <tbody>
        {tracks.map((t, i) => {
          const active = current?.id === t.id;
          return (
            <tr key={`${t.id}-${i}`} className={active ? "active" : ""} data-testid="track-row"
              onDoubleClick={() => t.available !== false && playQueue(tracks, i)}>
              <td className="col-cover">
                <div className="cover-play">
                  <Cover seed={t.album || t.title} size={44} />
                  <button type="button" className="overlay-play" aria-label={`Pusti ${t.title}`}
                    onClick={() => (active ? toggle() : playQueue(tracks, i))} disabled={t.available === false}>
                    {active && isPlaying ? <PauseIcon size={18} /> : <PlayIcon size={18} />}
                  </button>
                </div>
              </td>
              <td>
                <div className="t-title">{t.title}</div>
                <div className="t-artist">{t.artist}</div>
                {reasons && reasons[i] && <div className="reason">{reasons[i]}</div>}
                {t.available === false && <div className="reason warn">Nedostupno</div>}
              </td>
              <td className="col-album muted">{t.album || "—"}</td>
              <td className="col-genre">{t.genre ? <span className="chip">{t.genre}</span> : <span className="muted">—</span>}</td>
              <td className="col-time muted">{formatDuration(t.duration)}</td>
              <td className="actions">
                {playlists && <AddToPlaylist trackId={t.id} playlists={playlists} onDone={onAdded} />}
                {renderActions && renderActions(t, i)}
              </td>
            </tr>
          );
        })}
      </tbody>
    </table>
  );
}
