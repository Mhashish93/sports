import { Navigate, Outlet, useLocation } from "react-router-dom";
import { useAuth } from "./AuthProvider";
import { isPlayerOnlyAuth } from "../api/types";

const PLAYER_ALLOWED = new Set(["/dashboard", "/events"]);

export function PlayerRouteGate() {
  const { authMe, authMeReady } = useAuth();
  const loc = useLocation();
  if (!authMeReady || !isPlayerOnlyAuth(authMe)) return <Outlet />;
  const path = loc.pathname;
  if (PLAYER_ALLOWED.has(path)) return <Outlet />;
  return <Navigate to="/events" replace />;
}
