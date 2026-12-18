import { useEffect, useState } from "react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import { playlistApi } from "../api/index.js";
import { useAuth } from "../context/AuthContext.jsx";
import { usePlayer } from "../context/PlayerContext.jsx";
import Cover from "./Cover.jsx";
import { ClockIcon, DatabaseIcon, HomeIcon, LibraryIcon, SmileIcon, SparkIcon, UserIcon } from "./Icons.jsx";
import PlayerBar from "./PlayerBar.jsx";

export default function Layout() {
  const { user, isAdmin, logout } = useAuth();
  const { stop } = usePlayer();
  const navigate = useNavigate();
  const location = useLocation();
  const [library, setLibrary] = useState([]);

  useEffect(() => {
    playlistApi.mine().then((data) => setLibrary(Array.isArray(data) ? data : [])).catch(() => {});
  }, [location.pathname]);

  const onLogout = async () => {
    stop();
    await logout();
    navigate("/login");
  };

  const name = user?.display_name || user?.username || "";
  return (
    <div className="app">
      <aside className="sidebar">
        <div className="panel nav-panel">
          <div className="logo"><span className="logo-dot">♪</span> FINComposer</div>
          <nav>
            <NavLink to="/" end><HomeIcon /> Pretraga</NavLink>
            <NavLink to="/recommendations"><SparkIcon /> Preporuke</NavLink>
            <NavLink to="/mood"><SmileIcon /> Raspoloženje</NavLink>
            <NavLink to="/history"><ClockIcon /> Istorija</NavLink>
            <NavLink to="/profile"><UserIcon /> Profil</NavLink>
            {isAdmin && <NavLink to="/admin"><DatabaseIcon /> Ingestion</NavLink>}
          </nav>
        </div>
        <div className="panel library-panel">
          <NavLink to="/playlists" className="library-title"><LibraryIcon /> Plejliste</NavLink>
          <div className="library-list">
            {library.length === 0 && <p className="muted small">Napravite svoju prvu plejlistu.</p>}
            {library.map((p) => (
              <button type="button" key={p.id} className="library-item" onClick={() => navigate(`/playlists/${p.id}`)}>
                <Cover seed={p.name} size={44} />
                <span>
                  <span className="library-name">{p.name}</span>
                  <span className="muted small">Plejlista · {p.track_count} zapisa</span>
                </span>
              </button>
            ))}
          </div>
        </div>
      </aside>
      <main className="content">
        <header className="topbar">
          <div className="sidebar-user">
            <span className="avatar">{name.slice(0, 1).toUpperCase()}</span>
            <span className="user-name">{name}</span>
            <button type="button" className="pill-btn" onClick={onLogout}>Odjava</button>
          </div>
        </header>
        <div className="page">
          <Outlet />
        </div>
      </main>
      <PlayerBar />
    </div>
  );
}
