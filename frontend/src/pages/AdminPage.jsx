import { useCallback, useEffect, useState } from "react";
import { catalogApi, ingestionApi } from "../api/index.js";
import Message from "../components/Message.jsx";
import { formatBytes, formatDate } from "../utils/format.js";

export default function AdminPage() {
  const [catalog, setCatalog] = useState(null);
  const [stats, setStats] = useState(null);
  const [sources, setSources] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [form, setForm] = useState({ source: "demo", limit: 100 });
  const [errors, setErrors] = useState(null);
  const [msg, setMsg] = useState({});

  const load = useCallback(async () => {
    try {
      const [c, s, j] = await Promise.all([catalogApi.stats(), ingestionApi.stats(), ingestionApi.jobs()]);
      setCatalog(c);
      setStats(s);
      setJobs(j);
    } catch (err) {
      setMsg({ error: err.message });
    }
  }, []);

  useEffect(() => {
    load();
    ingestionApi.sources().then(setSources).catch(() => {});
  }, [load]);

  const active = jobs.some((j) => ["queued", "running", "cancelling"].includes(j.status));
  useEffect(() => {
    if (!active) return undefined;
    const t = setInterval(load, 3000);
    return () => clearInterval(t);
  }, [active, load]);

  const start = async (e) => {
    e.preventDefault();
    try {
      const job = await ingestionApi.start(form.source, Number(form.limit));
      setMsg({ success: `Pokrenut posao #${job.id} (${job.source})` });
      load();
    } catch (err) {
      setMsg({ error: err.message });
    }
  };

  const showErrors = async (id) => {
    try {
      setErrors({ id, rows: await ingestionApi.errors(id) });
    } catch (err) {
      setMsg({ error: err.message });
    }
  };

  const cancel = async (id) => {
    try {
      await ingestionApi.cancel(id);
      load();
    } catch (err) {
      setMsg({ error: err.message });
    }
  };

  return (
    <section>
      <div className="hero hero-admin">
        <p className="eyebrow">Administracija</p>
        <h1>Ingestion i stanje arhive</h1>
      </div>
      <Message error={msg.error} success={msg.success} />
      {catalog && (
        <div className="stats">
          <div className="stat"><b data-testid="catalog-tracks">{catalog.tracks}</b><span>zapisa u katalogu</span></div>
          <div className="stat"><b>{catalog.target_progress}%</b><span>od cilja {catalog.target}</span></div>
          <div className="stat"><b>{catalog.artists}</b><span>izvođača</span></div>
          <div className="stat"><b>{catalog.albums}</b><span>albuma</span></div>
          <div className="stat"><b>{catalog.genres}</b><span>žanrova</span></div>
          <div className="stat"><b>{formatBytes(catalog.total_bytes)}</b><span>audio podataka</span></div>
        </div>
      )}
      {stats && (
        <p className="muted">
          Evidencija ingestion-a: {Object.entries(stats.records_by_status).map(([k, v]) => `${k}: ${v}`).join(" · ") || "prazno"}
          {" · "}grešaka ukupno: {stats.errors_total}
        </p>
      )}
      <form className="card inline-form" onSubmit={start}>
        <select aria-label="Izvor" value={form.source} onChange={(e) => setForm({ ...form, source: e.target.value })}>
          {(sources.length ? sources : [{ name: "demo", available: true }]).map((s) => (
            <option key={s.name} value={s.name} disabled={!s.available}>
              {s.name}{s.available ? "" : ` (nedostupno: ${s.message})`}
            </option>
          ))}
        </select>
        <input aria-label="Broj zapisa" type="number" min="1" max="20000" value={form.limit}
          onChange={(e) => setForm({ ...form, limit: e.target.value })} />
        <button type="submit" className="primary" disabled={active}>Pokreni ingestion</button>
      </form>
      <table className="tracks">
        <thead>
          <tr><th>#</th><th>Izvor</th><th>Status</th><th>Novih</th><th>Već postoji</th><th>Duplikati</th>
            <th>Preskočeno</th><th>Greške</th><th>Početak</th><th /></tr>
        </thead>
        <tbody>
          {jobs.map((j) => (
            <tr key={j.id} data-testid="job-row">
              <td>{j.id}</td><td>{j.source}</td><td>{j.status}</td><td>{j.ingested}</td><td>{j.already_present}</td>
              <td>{j.duplicates}</td><td>{j.skipped}</td><td>{j.failed}</td><td>{formatDate(j.started_at)}</td>
              <td>
                <button type="button" className="link-btn" onClick={() => showErrors(j.id)}>Greške</button>
                {["queued", "running"].includes(j.status) && (
                  <button type="button" className="link-btn" onClick={() => cancel(j.id)}>Otkaži</button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {errors && (
        <div className="card">
          <h2>Greške posla #{errors.id}</h2>
          {errors.rows.length === 0 ? <p className="muted">Nema grešaka.</p> : (
            <ul className="errors">
              {errors.rows.map((e, i) => <li key={i}><b>{e.stage}</b> {e.source_id}: {e.message}</li>)}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
