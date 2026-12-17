import { useCallback, useEffect, useState } from "react";
import { catalogApi, playlistApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { coverStyle } from "../components/Cover.jsx";
import { SearchIcon } from "../components/Icons.jsx";
import Message from "../components/Message.jsx";
import Pagination from "../components/Pagination.jsx";
import TrackTable from "../components/TrackTable.jsx";

const FIELDS = [
  ["all", "Sve"],
  ["title", "Naslov"],
  ["artist", "Izvođač"],
  ["album", "Album"],
  ["genre", "Žanr"],
];

function greeting() {
  const h = new Date().getHours();
  if (h < 12) return "Dobro jutro";
  if (h < 18) return "Dobar dan";
  return "Dobro veče";
}

export default function SearchPage() {
  const { user } = useAuth();
  const [q, setQ] = useState("");
  const [field, setField] = useState("all");
  const [genre, setGenre] = useState("");
  const [genres, setGenres] = useState([]);
  const [playlists, setPlaylists] = useState([]);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);
  const [loading, setLoading] = useState(false);

  const run = useCallback(async (page = 1, params = { q, field, genre }) => {
    setLoading(true);
    setError(null);
    try {
      setResult(await catalogApi.search({ ...params, page, page_size: 20, sort: params.q ? "title" : "newest" }));
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [q, field, genre]);

  useEffect(() => {
    catalogApi.genres().then(setGenres).catch(() => {});
    playlistApi.mine().then(setPlaylists).catch(() => {});
    run(1, { q: "", field: "all", genre: "" });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const onSubmit = (e) => {
    e.preventDefault();
    run(1);
  };

  const pickGenre = (g) => {
    setGenre(g);
    run(1, { q, field, genre: g });
  };

  const onAdded = ({ ok, message }) => (ok ? setNotice(message) || setError(null) : setError(message));

  return (
    <section>
      <div className="hero hero-search">
        <p className="eyebrow">{greeting()}{user?.display_name ? `, ${user.display_name}` : ""}</p>
        <h1>Pretraga muzike</h1>
      </div>
      <form className="search-form" onSubmit={onSubmit} role="search">
        <div className="search-input">
          <SearchIcon size={20} />
          <input aria-label="Pojam za pretragu" placeholder="Šta želite da slušate? Naslov, izvođač, album ili žanr..." value={q}
            onChange={(e) => setQ(e.target.value)} />
        </div>
        <select aria-label="Polje pretrage" value={field} onChange={(e) => setField(e.target.value)}>
          {FIELDS.map(([v, l]) => <option key={v} value={v}>{l}</option>)}
        </select>
        <select aria-label="Žanr" value={genre} onChange={(e) => setGenre(e.target.value)}>
          <option value="">Svi žanrovi</option>
          {genres.map((g) => <option key={g.name} value={g.name}>{g.name} ({g.count})</option>)}
        </select>
        <button type="submit" className="primary">Traži</button>
      </form>
      {genres.length > 0 && (
        <div className="genre-section">
          <h2>Pregledaj žanrove</h2>
          <div className="genre-grid">
            {genres.slice(0, 12).map((g) => (
              <button type="button" key={g.name} className={`genre-tile ${genre === g.name ? "selected" : ""}`}
                style={{ background: coverStyle(g.name).background }} onClick={() => pickGenre(genre === g.name ? "" : g.name)}>
                <span className="genre-name">{g.name}</span>
                <span className="genre-count">{g.count} zapisa</span>
              </button>
            ))}
          </div>
        </div>
      )}
      <Message error={error} success={!error ? notice : null} />
      {result && result.total > 0 && <h2 className="section-title">{genre ? `Žanr: ${genre}` : q ? "Rezultati" : "Sve pesme"}</h2>}
      {loading && <p className="muted">Učitavanje...</p>}
      {result && !loading && result.total === 0 && <p className="muted">Nema rezultata za zadatu pretragu.</p>}
      {result && result.total > 0 && (
        <>
          <TrackTable tracks={result.items} playlists={playlists} onAdded={onAdded} />
          <Pagination page={result.page} pages={result.pages} total={result.total} onChange={(p) => run(p)} />
        </>
      )}
    </section>
  );
}
