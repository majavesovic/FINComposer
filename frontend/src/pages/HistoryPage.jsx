import { useCallback, useEffect, useState } from "react";
import { historyApi } from "../api/index.js";
import Message from "../components/Message.jsx";
import Pagination from "../components/Pagination.jsx";
import { formatDate, formatDuration } from "../utils/format.js";

const LABELS = { started: "Započeto", completed: "Do kraja", skipped: "Preskočeno" };

export default function HistoryPage() {
  const [data, setData] = useState(null);
  const [stats, setStats] = useState(null);
  const [onlyListens, setOnlyListens] = useState(false);
  const [error, setError] = useState(null);

  const load = useCallback(async (page = 1) => {
    try {
      const [h, s] = await Promise.all([historyApi.list({ page, page_size: 20, only_listens: onlyListens || undefined }),
        historyApi.stats()]);
      setData(h);
      setStats(s);
    } catch (err) {
      setError(err.message);
    }
  }, [onlyListens]);

  useEffect(() => {
    load(1);
  }, [load]);

  return (
    <section>
      <div className="hero hero-history">
        <p className="eyebrow">Nedavno slušano</p>
        <h1>Istorija slušanja</h1>
      </div>
      <Message error={error} />
      {stats && (
        <div className="stats">
          <div className="stat"><b>{stats.started}</b><span>započeto</span></div>
          <div className="stat"><b data-testid="completed-count">{stats.completed_listens}</b><span>odslušano do kraja</span></div>
          <div className="stat"><b>{stats.skipped}</b><span>preskočeno</span></div>
          <div className="stat"><b>{stats.unique_tracks}</b><span>različitih zapisa</span></div>
        </div>
      )}
      <label className="checkbox">
        <input type="checkbox" checked={onlyListens} onChange={(e) => setOnlyListens(e.target.checked)} />
        Samo stvarna slušanja
      </label>
      {data && data.items.length === 0 && <p className="muted">Istorija je prazna. Pustite neku pesmu!</p>}
      {data && data.items.length > 0 && (
        <>
          <table className="tracks">
            <thead><tr><th>Vreme</th><th>Zapis</th><th>Događaj</th><th>Pozicija</th></tr></thead>
            <tbody>
              {data.items.map((e) => (
                <tr key={e.id}>
                  <td>{formatDate(e.created_at)}</td>
                  <td>{e.track ? `${e.track.title} — ${e.track.artist}` : `#${e.track_id}`}</td>
                  <td>
                    {LABELS[e.event_type] || e.event_type}
                    {e.event_type === "completed" && !e.counts_as_listen && <span className="muted"> (prekratko)</span>}
                  </td>
                  <td>{formatDuration(e.position_sec)} / {formatDuration(e.duration_sec)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination page={data.page} pages={data.pages} total={data.total} onChange={load} />
        </>
      )}
    </section>
  );
}
