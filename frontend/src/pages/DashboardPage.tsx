import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { apiJson } from "../api/client";
import type { CoachMe } from "../api/types";
import { isPlayerOnlyAuth } from "../api/types";

export function DashboardPage() {
  const { session, authMe, authMeError } = useAuth();
  const playerOnly = isPlayerOnlyAuth(authMe);
  const [coach, setCoach] = useState<CoachMe | null>(null);
  const [coachError, setCoachError] = useState<string | null>(null);

  useEffect(() => {
    if (!authMe || authMe.coach_id == null) {
      setCoach(null);
      setCoachError(null);
      return;
    }
    let cancelled = false;
    setCoachError(null);
    void (async () => {
      try {
        const c = await apiJson<CoachMe>("/api/v1/coaches/me");
        if (!cancelled) setCoach(c);
      } catch (e) {
        if (!cancelled) setCoachError(e instanceof Error ? e.message : "Coach profile failed");
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [authMe?.coach_id, authMe]);

  const sub = session?.user?.id;

  return (
    <div className="stack page">
      <h1>Dashboard</h1>
      {authMeError && (
        <div className="banner error">
          <p>
            <strong>API:</strong> {authMeError.message}
          </p>
        </div>
      )}
      {authMe && authMe.person_id == null && (
        <div className="banner warn">
          <p>
            No <code>persons</code> row linked to this Supabase user yet. If a row exists with your <strong>same email</strong>{" "}
            and <code>auth_subject</code> is empty, the API <strong>auto-links</strong> on this request (requires verified
            email in Supabase). Otherwise use an <Link to="/admin/invites">invite</Link> or add the row manually. Your{" "}
            <code>sub</code>: <code>{sub}</code>
          </p>
        </div>
      )}
      {authMe && authMe.person_id != null && (
        <section className="card">
          <h2>Your account</h2>
          {authMe.is_platform_admin && (
            <p>
              <span className="badge">Platform admin</span> — <Link to="/admin/invites">Manage invites</Link> ·{" "}
              <Link to="/coaches">View / add coaches</Link>
            </p>
          )}
          <dl className="kv">
            <dt>Name</dt>
            <dd>{authMe.name}</dd>
            <dt>Email</dt>
            <dd>{authMe.email}</dd>
            <dt>Person id</dt>
            <dd>{authMe.person_id}</dd>
            <dt>auth_subject</dt>
            <dd>
              {authMe.auth_subject ? <code>{authMe.auth_subject}</code> : <span className="muted">—</span>}
            </dd>
            <dt>Coach id</dt>
            <dd>{authMe.coach_id ?? <span className="muted">—</span>}</dd>
            <dt>Athlete id</dt>
            <dd>{authMe.athlete_id ?? <span className="muted">—</span>}</dd>
          </dl>
        </section>
      )}
      {coachError && (
        <div className="banner error">
          <strong>Coach API:</strong> {coachError}
          {(coachError.toLowerCase().includes("no coach linked") || coachError.toLowerCase().includes("forbidden")) &&
            sub && (
              <p className="mt">
                Set <code>persons.auth_subject</code> to <code>{sub}</code> for a coach&apos;s person row, or redeem a coach invite.
              </p>
            )}
        </div>
      )}
      {coach && (
        <section className="card">
          <h2>Coach profile</h2>
          <dl className="kv">
            <dt>Coach id</dt>
            <dd>{coach.id}</dd>
            <dt>Notes</dt>
            <dd>{coach.notes ?? "—"}</dd>
            <dt>Payment tier</dt>
            <dd>{coach.payment_tier ?? "—"}</dd>
            <dt>Team ids</dt>
            <dd>{coach.team_ids?.length ? coach.team_ids.join(", ") : "—"}</dd>
          </dl>
        </section>
      )}
      {authMe?.coach_id == null && authMe?.person_id != null && !authMe.is_platform_admin && (
        <p className="muted">You do not have a coach profile yet. Accept a <strong>coach</strong> invite (same email as Supabase).</p>
      )}
      {authMe?.is_platform_admin && authMe.coach_id == null && (
        <p className="muted">
          You are a platform admin without a personal coach row — <strong>Coach profile</strong> below only appears if you also have a <code>coaches</code> record.{" "}
          <Link to="/coaches">Open Coaches</Link> to list every coach and create new ones.
        </p>
      )}
      {!playerOnly && (
        <section className="card">
          <h2>Next steps</h2>
          <ul>
            <li>
              <Link to="/teams">Manage teams</Link>
              {authMe?.is_platform_admin ? <span className="muted"> (you see all teams)</span> : <span className="muted"> (requires coach profile)</span>}
            </li>
            <li>
              <Link to="/events">Schedule events</Link>
            </li>
            <li>
              <Link to="/athletes">Manage athletes</Link>
            </li>
          </ul>
        </section>
      )}
    </div>
  );
}
