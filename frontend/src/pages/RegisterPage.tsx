import { FormEvent, useEffect, useState } from "react";
import { Link, Navigate, useLocation } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { captureInviteFromSearch } from "../lib/inviteStorage";
import { getSupabase } from "../lib/supabase";

export function RegisterPage() {
  const { session, loading, configured } = useAuth();
  const location = useLocation();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [info, setInfo] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    captureInviteFromSearch(location.search);
  }, [location.search]);

  if (loading) {
    return (
      <div className="centered">
        <p>Loading…</p>
      </div>
    );
  }
  if (configured && session) {
    return <Navigate to="/dashboard" replace />;
  }

  async function onSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    setInfo(null);
    if (!configured) {
      setError("Configure Supabase env vars in frontend/.env first.");
      return;
    }
    setBusy(true);
    try {
      const { data, error: err } = await getSupabase().auth.signUp({ email, password });
      if (err) {
        setError(err.message);
        return;
      }
      if (data.session) {
        setInfo("Account created. You are signed in.");
      } else {
        setInfo("Check your email to confirm your account (if confirmation is enabled in Supabase).");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign up failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="auth-page">
      <div className="auth-card">
        <h1>Register</h1>
        {location.search.includes("invite=") && (
          <p className="banner ok">You have an invite link. Use the same email the coach or admin entered.</p>
        )}
        {!configured && (
          <p className="banner warn">
            Add <code>VITE_SUPABASE_URL</code> and <code>VITE_SUPABASE_ANON_KEY</code> in{" "}
            <code>frontend/.env</code>.
          </p>
        )}
        {error && <p className="banner error">{error}</p>}
        {info && <p className="banner ok">{info}</p>}
        <form onSubmit={onSubmit} className="stack">
          <label>
            Email
            <input
              type="email"
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              required
            />
          </label>
          <label>
            Password
            <input
              type="password"
              autoComplete="new-password"
              minLength={6}
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              required
            />
          </label>
          <button type="submit" className="btn primary" disabled={busy}>
            {busy ? "Creating account…" : "Create account"}
          </button>
        </form>
        <p className="muted">
          Already have an account? <Link to="/login">Sign in</Link>
        </p>
      </div>
    </div>
  );
}
