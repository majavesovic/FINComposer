import { usePlayer } from "../context/PlayerContext.jsx";
import { formatDuration } from "../utils/format.js";
import Cover from "./Cover.jsx";
import { NextIcon, PauseIcon, PlayIcon, PrevIcon, VolumeIcon } from "./Icons.jsx";

export default function PlayerBar() {
  const { current, isPlaying, currentTime, duration, error, volume, hasNext, hasPrev, queue, index, toggle, next,
    prev, seek, setVolume } = usePlayer();
  const pct = duration ? Math.min(100, (currentTime / duration) * 100) : 0;

  return (
    <footer className="player" data-testid="player">
      <div className="player-info">
        {current ? (
          <>
            <Cover seed={current.album || current.title} size={56} />
            <div className="player-text">
              <div className="player-title" data-testid="player-title">{current.title}</div>
              <div className="player-artist" data-testid="player-artist">{current.artist}</div>
            </div>
          </>
        ) : (
          <div className="muted">Ništa se ne reprodukuje</div>
        )}
      </div>
      <div className="player-center">
        <div className="player-controls">
          <button type="button" className="ctrl" aria-label="Prethodni" onClick={prev}
            disabled={!current || (!hasPrev && currentTime < 1)}><PrevIcon size={18} /></button>
          <button type="button" className="play-btn" aria-label={isPlaying ? "Pauziraj" : "Pusti"} onClick={toggle}
            disabled={!current} data-testid="play-toggle">
            {isPlaying ? <PauseIcon size={18} /> : <PlayIcon size={18} />}
          </button>
          <button type="button" className="ctrl" aria-label="Sledeći" onClick={next}
            disabled={!current || !hasNext}><NextIcon size={18} /></button>
        </div>
        <div className="player-progress">
          <span>{formatDuration(currentTime)}</span>
          <input type="range" className="slider" aria-label="Pozicija" min="0" max={duration || 0} step="0.5"
            value={Math.min(currentTime, duration || 0)} style={{ "--pct": `${pct}%` }}
            onChange={(e) => seek(Number(e.target.value))} disabled={!current} />
          <span>{formatDuration(duration)}</span>
        </div>
        {error && <div className="player-error" role="alert">{error}</div>}
      </div>
      <div className="player-right">
        {queue.length > 0 && <span className="muted small">{index + 1} / {queue.length}</span>}
        <VolumeIcon size={18} className="muted-icon" />
        <input type="range" className="slider volume" aria-label="Jačina zvuka" min="0" max="1" step="0.05"
          value={volume} style={{ "--pct": `${volume * 100}%` }} onChange={(e) => setVolume(Number(e.target.value))} />
      </div>
    </footer>
  );
}
