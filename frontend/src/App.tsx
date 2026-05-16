import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";
import { AuthProvider } from "./auth/AuthProvider";
import { PlayerRouteGate } from "./auth/PlayerRouteGate";
import { ProtectedRoute } from "./auth/ProtectedRoute";
import { AppLayout } from "./layout/AppLayout";
import { AdminInvitesPage } from "./pages/AdminInvitesPage";
import { AthletesPage } from "./pages/AthletesPage";
import { CoachesPage } from "./pages/CoachesPage";
import { DashboardPage } from "./pages/DashboardPage";
import { EventsPage } from "./pages/EventsPage";
import { LoginPage } from "./pages/LoginPage";
import { RegisterPage } from "./pages/RegisterPage";
import { TeamsPage } from "./pages/TeamsPage";
import { VoicePage } from "./pages/VoicePage";

export default function App() {
  return (
    <BrowserRouter>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/register" element={<RegisterPage />} />
          <Route element={<ProtectedRoute />}>
            <Route element={<PlayerRouteGate />}>
              <Route element={<AppLayout />}>
                <Route path="/" element={<Navigate to="/dashboard" replace />} />
                <Route path="/dashboard" element={<DashboardPage />} />
                <Route path="/admin/invites" element={<AdminInvitesPage />} />
                <Route path="/coaches" element={<CoachesPage />} />
                <Route path="/teams" element={<TeamsPage />} />
                <Route path="/events" element={<EventsPage />} />
                <Route path="/voice" element={<VoicePage />} />
                <Route path="/athletes" element={<AthletesPage />} />
              </Route>
            </Route>
          </Route>
          <Route path="*" element={<Navigate to="/dashboard" replace />} />
        </Routes>
      </AuthProvider>
    </BrowserRouter>
  );
}
