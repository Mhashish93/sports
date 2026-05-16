import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthProvider";

export function ProtectedRoute() {
  const { session, loading, configured, authMeReady } = useAuth();
  const location = useLocation();

  if (loading) {
    return (
      <div className="centered">
        <p>Loading session…</p>
      </div>
    );
  }
  if (!configured) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (!session) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  if (!authMeReady) {
    return (
      <div className="centered">
        <p>Loading profile…</p>
      </div>
    );
  }
  return <Outlet />;
}
