import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { historyApi } from "../api/index.js";
import { streamUrl } from "../api/client.js";

const PlayerContext = createContext(null);

function newPlayId() {
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 8)}`;
}

/**
 * Globalni plejer: red reprodukcije, kontrole i belezenje događaja slušanja.
 * started  -> kad krene reprodukcija zapisa
 * completed-> kad plejer stigne do kraja (backend odlucuje da li je to "stvarno slušanje")
 * skipped  -> kad korisnik predje na drugi zapis pre kraja
 */
export function PlayerProvider({ children }) {
  const audioRef = useRef(null);
  if (audioRef.current === null && typeof Audio !== "undefined") audioRef.current = new Audio();
  const [queue, setQueue] = useState([]);
  const [index, setIndex] = useState(-1);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [error, setError] = useState(null);
  const [volume, setVolumeState] = useState(0.8);
  const playRef = useRef({ playId: null, startedSent: false, finished: false });
  const stateRef = useRef({ queue, index });
  stateRef.current = { queue, index };

  const current = index >= 0 && index < queue.length ? queue[index] : null;

  const sendEvent = useCallback((track, eventType) => {
    if (!track) return;
    const audio = audioRef.current;
    historyApi
      .event({
        track_id: track.id,
        event_type: eventType,
        play_id: playRef.current.playId,
        position_sec: Math.round((audio?.currentTime || 0) * 10) / 10,
        duration_sec: audio && Number.isFinite(audio.duration) ? audio.duration : track.duration || null,
      })
      .catch(() => {});
  }, []);

  const skipCurrentIfUnfinished = useCallback(() => {
    const { queue: q, index: i } = stateRef.current;
    const track = q[i];
    if (track && playRef.current.startedSent && !playRef.current.finished) {
      playRef.current.finished = true;
      sendEvent(track, "skipped");
    }
  }, [sendEvent]);

  // učitavanje novog zapisa
  useEffect(() => {
    const audio = audioRef.current;
    if (!audio || !current) return;
    setError(null);
    setCurrentTime(0);
    setDuration(current.duration || 0);
    playRef.current = { playId: newPlayId(), startedSent: false, finished: false };
    if (current.available === false) {
      setIsPlaying(false);
      setError(`Zapis "${current.title}" trenutno nije dostupan.`);
      return;
    }
    audio.src = streamUrl(current.id);
    audio.volume = volume;
    const p = audio.play();
    if (p && typeof p.catch === "function") {
      p.catch((e) => {
        if (e && e.name === "NotAllowedError") setError("Pritisnite ▶ da biste pokrenuli reprodukciju.");
        setIsPlaying(false);
      });
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [current?.id, index, queue]);

  const next = useCallback(() => {
    skipCurrentIfUnfinished();
    const { queue: q, index: i } = stateRef.current;
    if (i < q.length - 1) setIndex(i + 1);
    else {
      audioRef.current?.pause();
      setIsPlaying(false);
    }
  }, [skipCurrentIfUnfinished]);

  const prev = useCallback(() => {
    const audio = audioRef.current;
    if (audio && audio.currentTime > 3) {
      audio.currentTime = 0;
      return;
    }
    skipCurrentIfUnfinished();
    const { index: i } = stateRef.current;
    if (i > 0) setIndex(i - 1);
    else if (audio) audio.currentTime = 0;
  }, [skipCurrentIfUnfinished]);

  // događaji audio elementa
  useEffect(() => {
    const audio = audioRef.current;
    if (!audio) return undefined;
    const onPlay = () => {
      setIsPlaying(true);
      const { queue: q, index: i } = stateRef.current;
      if (!playRef.current.startedSent && q[i]) {
        playRef.current.startedSent = true;
        sendEvent(q[i], "started");
      }
    };
    const onPause = () => setIsPlaying(false);
    const onTime = () => setCurrentTime(audio.currentTime || 0);
    const onMeta = () => Number.isFinite(audio.duration) && setDuration(audio.duration);
    const onEnded = () => {
      const { queue: q, index: i } = stateRef.current;
      if (q[i] && !playRef.current.finished) {
        playRef.current.finished = true;
        sendEvent(q[i], "completed");
      }
      setIsPlaying(false);
      if (i < q.length - 1) setIndex(i + 1);
    };
    const onError = () => {
      const { queue: q, index: i } = stateRef.current;
      if (!q[i]) return;
      setIsPlaying(false);
      setError(`Audio datoteka za "${q[i].title}" nije dostupna ili je neispravna.`);
    };
    audio.addEventListener("play", onPlay);
    audio.addEventListener("pause", onPause);
    audio.addEventListener("timeupdate", onTime);
    audio.addEventListener("loadedmetadata", onMeta);
    audio.addEventListener("ended", onEnded);
    audio.addEventListener("error", onError);
    return () => {
      audio.removeEventListener("play", onPlay);
      audio.removeEventListener("pause", onPause);
      audio.removeEventListener("timeupdate", onTime);
      audio.removeEventListener("loadedmetadata", onMeta);
      audio.removeEventListener("ended", onEnded);
      audio.removeEventListener("error", onError);
    };
  }, [sendEvent]);

  const playQueue = useCallback(
    (tracks, startIndex = 0) => {
      if (!tracks || tracks.length === 0) {
        setError("Nema zapisa za reprodukciju.");
        return;
      }
      skipCurrentIfUnfinished();
      setQueue([...tracks]);
      setIndex(Math.min(Math.max(startIndex, 0), tracks.length - 1));
    },
    [skipCurrentIfUnfinished]
  );

  const playTrack = useCallback((track) => playQueue([track], 0), [playQueue]);

  const toggle = useCallback(() => {
    const audio = audioRef.current;
    if (!audio || !stateRef.current.queue[stateRef.current.index]) return;
    if (audio.paused) {
      setError(null);
      const p = audio.play();
      if (p && typeof p.catch === "function") p.catch(() => setIsPlaying(false));
    } else audio.pause();
  }, []);

  const seek = useCallback((t) => {
    if (audioRef.current) audioRef.current.currentTime = t;
    setCurrentTime(t);
  }, []);

  const setVolume = useCallback((v) => {
    setVolumeState(v);
    if (audioRef.current) audioRef.current.volume = v;
  }, []);

  const stop = useCallback(() => {
    audioRef.current?.pause();
    setQueue([]);
    setIndex(-1);
    setIsPlaying(false);
  }, []);

  const value = useMemo(
    () => ({
      queue, index, current, isPlaying, currentTime, duration, error, volume,
      hasNext: index < queue.length - 1, hasPrev: index > 0,
      playQueue, playTrack, toggle, next, prev, seek, setVolume, stop, audio: audioRef.current,
    }),
    [queue, index, current, isPlaying, currentTime, duration, error, volume, playQueue, playTrack, toggle, next,
      prev, seek, setVolume, stop]
  );
  return <PlayerContext.Provider value={value}>{children}</PlayerContext.Provider>;
}

export function usePlayer() {
  const ctx = useContext(PlayerContext);
  if (!ctx) throw new Error("usePlayer mora biti unutar PlayerProvider-a");
  return ctx;
}
