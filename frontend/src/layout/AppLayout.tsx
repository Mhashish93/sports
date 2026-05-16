import { Link, NavLink, Outlet } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { isPlayerOnlyAuth } from "../api/types";

export function AppLayout() {
  const { signOut, session, authMe } = useAuth();
  const playerOnly = isPlayerOnlyAuth(authMe);

  return (
    <div className="app-shell">
      <header className="app-header">
        <Link to="/dashboard" className="brand">
          Sports scheduling
        </Link>
        <nav className="nav">
          <NavLink to="/dashboard" end>
            Dashboard
          </NavLink>
          {!playerOnly && authMe?.is_platform_admin && (
            <>
              <NavLink to="/coaches">Coaches</NavLink>
              <NavLink to="/admin/invites">Admin invites</NavLink>
            </>
          )}
          {!playerOnly && (
            <>
              <NavLink to="/teams">Teams</NavLink>
              <NavLink to="/events">Events</NavLink>
              <NavLink to="/voice">Voice</NavLink>
              <NavLink to="/athletes">Athletes</NavLink>
            </>
          )}
          {playerOnly && <NavLink to="/events">Events</NavLink>}
        </nav>
        <div className="header-actions">
          {session?.user?.email && <span className="muted">{session.user.email}</span>}
          <button type="button" className="btn ghost" onClick={() => void signOut()}>
            Sign out
          </button>
        </div>
      </header>
      <main className="app-main">
        <Outlet />
      </main>
    </div>
  );
}
