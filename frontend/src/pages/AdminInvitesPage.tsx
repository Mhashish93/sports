import { FormEvent, useCallback, useEffect, useState } from "react";
import { apiJson } from "../api/client";
import { useAuth } from "../auth/AuthProvider";
import type { InviteRead, Team } from "../api/types";

export function AdminInvitesPage() {
  const { authMe, authMeError } = useAuth();
  const [invites, setInvites] = useState<InviteRead[]>([]);
  const [teams, setTeams] = useState<Team[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [email, setEmail] = useState("");
  const [kind, setKind] = useState<"coach" | "admin">("coach");
  const [displayName, setDisplayName] = useState("");
  const [teamId, setTeamId] = useState<number | "">("");

  const loadInvites = useCallback(async () => {
    setError(null);
    try {
      const list = await apiJson<InviteRead[]>("/api/v1/admin/invites?pending_only=true");
      setInvites(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load invites");
    }
  }, []);

  const loadTeams = useCallback(async () => {
    try {
      const t = await apiJson<Team[]>("/api/v1/teams");
      setTeams(t);
    } catch {
      setTeams([]);
    }
  }, []);

  useEffect(() => {
    if (!authMe?.is_platform_admin) return;
    void loadInvites();
    void loadTeams();
  }, [authMe?.is_platform_admin, authMe?.person_id, loadInvites, loadTeams]);

  useEffect(() => {
    if (kind === "admin") {
      setTeamId("");
      return;
    }
    if (teams.length > 0 && teamId === "") setTeamId(teams[0].id);
  }, [kind, teams, teamId]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    if (kind === "coach" && teamId === "") {
      setError("Select a team for the coach invite.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      const body: Record<string, unknown> = {
        email,
        kind,
        display_name: displayName.trim() || null,
      };
      if (kind === "coach") body.team_id = teamId;
      await apiJson<InviteRead>("/api/v1/admin/invites", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setEmail("");
      setDisplayName("");
      await loadInvites();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  const teamName = (id: number | null) => {
    if (id == null) return "—";
    const t = teams.find((x) => x.id === id);
    return t ? t.name : `#${id}`;
  };

  if (authMeError) {
    return (
      <div className="page">
        <h1>Admin</h1>
        <p className="banner error">{authMeError.message}</p>
      </div>
    );
  }

  if (!authMe) {
    return (
      <div className="page">
        <h1>Admin</h1>
        <p className="banner error">Could not load your account.</p>
      </div>
    );
  }

  if (!authMe.is_platform_admin) {
    return (
      <div className="page">
        <h1>Admin</h1>
        <p className="banner error">Platform admin only. Your account does not have this role.</p>
      </div>
    );
  }

  function inviteUrl(token: string): string {
    return `${window.location.origin}/register?invite=${encodeURIComponent(token)}`;
  }

  return (
    <div className="stack page">
      <h1>Invites (admin)</h1>
      <p className="muted">
        Create an invite, then send the link to the user. They must register or sign in with the <strong>same email</strong> as the invite.{" "}
        <strong>Coach</strong> invites must include a team; when the invite is redeemed, the coach is linked to that team.
      </p>
      {error && <p className="banner error">{error}</p>}

      <section className="card">
        <h2>New invite</h2>
        <form onSubmit={onCreate} className="stack">
          <label>
            Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>
            Role
            <select value={kind} onChange={(e) => setKind(e.target.value as "coach" | "admin")}>
              <option value="coach">Coach</option>
              <option value="admin">Platform admin</option>
            </select>
          </label>
          {kind === "coach" && (
            <label>
              Team (assigned on redeem)
              <select
                value={teamId === "" ? "" : String(teamId)}
                onChange={(e) => setTeamId(e.target.value ? Number(e.target.value) : "")}
                required
              >
                {teams.length === 0 ? <option value="">No teams — create one first</option> : null}
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
          )}
          <label>
            Display name (optional)
            <input value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
          </label>
          <button type="submit" className="btn primary" disabled={busy || (kind === "coach" && (teamId === "" || teams.length === 0))}>
            Create invite
          </button>
        </form>
      </section>

      <section className="card">
        <h2>Pending invites</h2>
        {invites.length === 0 ? (
          <p className="muted">None.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Email</th>
                <th>Kind</th>
                <th>Team</th>
                <th>Expires</th>
                <th>Link</th>
              </tr>
            </thead>
            <tbody>
              {invites.map((inv) => (
                <tr key={inv.id}>
                  <td>{inv.email}</td>
                  <td>{inv.kind}</td>
                  <td>{teamName(inv.team_id)}</td>
                  <td>
                    <code>{inv.expires_at}</code>
                  </td>
                  <td>
                    <input readOnly className="mono-input" value={inviteUrl(inv.token)} size={50} />
                    <button
                      type="button"
                      className="btn small ghost"
                      onClick={() => void navigator.clipboard.writeText(inviteUrl(inv.token))}
                    >
                      Copy
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </section>
    </div>
  );
}
