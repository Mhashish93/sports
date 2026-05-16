import { FormEvent, useEffect, useState } from "react";
import { apiFetch, apiJson, readApiError } from "../api/client";
import type { Athlete, InviteRead, Paginated, Team } from "../api/types";
import { pageQuery } from "../api/types";
import { PaginationBar } from "../components/PaginationBar";

export function AthletesPage() {
  const [teams, setTeams] = useState<Team[]>([]);
  const [athletesData, setAthletesData] = useState<Paginated<Athlete> | null>(null);
  const [listPage, setListPage] = useState(1);
  const athletes = athletesData?.items ?? [];
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [inviteEmail, setInviteEmail] = useState("");
  const [inviteTeamId, setInviteTeamId] = useState<number | "">("");
  const [inviteInfo, setInviteInfo] = useState<string | null>(null);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [position, setPosition] = useState("");
  const [selectedTeams, setSelectedTeams] = useState<Record<number, boolean>>({});

  const [editId, setEditId] = useState<number | null>(null);

  async function load() {
    setError(null);
    try {
      const [tlist, pag] = await Promise.all([
        apiJson<Team[]>("/api/v1/teams"),
        apiJson<Paginated<Athlete>>(`/api/v1/athletes${pageQuery(listPage)}`),
      ]);
      setTeams(tlist);
      setAthletesData(pag);
      if (tlist.length && inviteTeamId === "") setInviteTeamId(tlist[0].id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load data");
    }
  }

  useEffect(() => {
    void load();
  }, [listPage]);

  function toggleTeam(id: number, on: boolean) {
    setSelectedTeams((prev) => ({ ...prev, [id]: on }));
  }

  function teamIdsFromSelection(): number[] {
    return teams.filter((t) => selectedTeams[t.id]).map((t) => t.id);
  }

  async function onInviteAthlete(e: FormEvent) {
    e.preventDefault();
    if (inviteTeamId === "") {
      setError("Select a team for the invite.");
      return;
    }
    setBusy(true);
    setError(null);
    setInviteInfo(null);
    try {
      const inv = await apiJson<InviteRead>("/api/v1/coaches/invites/athlete", {
        method: "POST",
        body: JSON.stringify({
          email: inviteEmail,
          team_id: inviteTeamId,
          display_name: null,
        }),
      });
      const url = `${window.location.origin}/register?invite=${encodeURIComponent(inv.token)}`;
      setInviteInfo(`Share this link with the player (same email as invite): ${url}`);
      setInviteEmail("");
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Invite failed");
    } finally {
      setBusy(false);
    }
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiJson<Athlete>("/api/v1/athletes", {
        method: "POST",
        body: JSON.stringify({
          name,
          email,
          position: position.trim() || null,
          team_ids: teamIdsFromSelection(),
        }),
      });
      setName("");
      setEmail("");
      setPosition("");
      setSelectedTeams({});
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: number) {
    if (!window.confirm("Delete this athlete?")) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/athletes/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await readApiError(res));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack page">
      <h1>Athletes</h1>
      {error && <p className="banner error">{error}</p>}
      {inviteInfo && <p className="banner ok">{inviteInfo}</p>}

      <section className="card">
        <h2>Invite player by email</h2>
        <p className="muted">Creates an invite for your team. They register with the same email and open the link.</p>
        <form onSubmit={onInviteAthlete} className="stack form-grid">
          <label>
            Team
            <select
              value={inviteTeamId === "" ? "" : String(inviteTeamId)}
              onChange={(e) => setInviteTeamId(e.target.value ? Number(e.target.value) : "")}
            >
              {teams.map((t) => (
                <option key={t.id} value={t.id}>
                  {t.name}
                </option>
              ))}
            </select>
          </label>
          <label>
            Player email
            <input type="email" value={inviteEmail} onChange={(e) => setInviteEmail(e.target.value)} required />
          </label>
          <button type="submit" className="btn primary" disabled={busy || teams.length === 0}>
            Create invite link
          </button>
        </form>
      </section>

      <section className="card">
        <h2>New athlete</h2>
        <form onSubmit={onCreate} className="stack">
          <div className="form-grid">
            <label>
              Name
              <input value={name} onChange={(e) => setName(e.target.value)} required />
            </label>
            <label>
              Email
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
            <label>
              Position
              <input value={position} onChange={(e) => setPosition(e.target.value)} />
            </label>
          </div>
          <fieldset className="fieldset">
            <legend>Teams (your teams)</legend>
            {teams.length === 0 ? (
              <p className="muted">Create a team first.</p>
            ) : (
              <div className="checks">
                {teams.map((t) => (
                  <label key={t.id} className="check">
                    <input
                      type="checkbox"
                      checked={Boolean(selectedTeams[t.id])}
                      onChange={(e) => toggleTeam(t.id, e.target.checked)}
                    />
                    {t.name}
                  </label>
                ))}
              </div>
            )}
          </fieldset>
          <button type="submit" className="btn primary" disabled={busy}>
            Create athlete
          </button>
        </form>
      </section>

      <section className="card">
        <h2>All athletes ({athletesData?.total ?? 0})</h2>
        {athletes.length === 0 ? (
          <p className="muted">No athletes in the database.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>Email</th>
                <th>Teams</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {athletes.map((a) => (
                <tr key={a.id}>
                  <td>{a.name}</td>
                  <td>{a.email}</td>
                  <td>{a.team_ids.join(", ") || "—"}</td>
                  <td className="actions">
                    <button
                      type="button"
                      className="btn small ghost"
                      onClick={() => setEditId(editId === a.id ? null : a.id)}
                      disabled={busy}
                    >
                      {editId === a.id ? "Close" : "Edit"}
                    </button>
                    <button type="button" className="btn small danger" onClick={() => void onDelete(a.id)} disabled={busy}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {athletesData && (
          <PaginationBar
            page={athletesData.page}
            pageSize={athletesData.page_size}
            total={athletesData.total}
            onPageChange={setListPage}
          />
        )}
        {editId != null ? (
          (() => {
            const a = athletes.find((x) => x.id === editId);
            if (!a) return null;
            return (
              <AthleteEditor
                key={a.id}
                athlete={a}
                teams={teams}
                onDone={() => {
                  setEditId(null);
                  void load();
                }}
              />
            );
          })()
        ) : null}
      </section>
    </div>
  );
}

function AthleteEditor({
  athlete,
  teams,
  onDone,
}: {
  athlete: Athlete;
  teams: Team[];
  onDone: () => void;
}) {
  const [name, setName] = useState(athlete.name);
  const [email, setEmail] = useState(athlete.email);
  const [position, setPosition] = useState(athlete.position ?? "");
  const [selected, setSelected] = useState<Record<number, boolean>>(() => {
    const m: Record<number, boolean> = {};
    for (const id of athlete.team_ids) m[id] = true;
    return m;
  });
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSave(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const team_ids = teams.filter((t) => selected[t.id]).map((t) => t.id);
      await apiJson<Athlete>(`/api/v1/athletes/${athlete.id}`, {
        method: "PATCH",
        body: JSON.stringify({
          name,
          email,
          position: position.trim() || null,
          team_ids,
        }),
      });
      onDone();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="card nested">
      <h3>Edit athlete #{athlete.id}</h3>
      {error && <p className="banner error">{error}</p>}
      <form onSubmit={onSave} className="stack">
        <div className="form-grid">
          <label>
            Name
            <input value={name} onChange={(e) => setName(e.target.value)} required />
          </label>
          <label>
            Email
            <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
          </label>
          <label>
            Position
            <input value={position} onChange={(e) => setPosition(e.target.value)} />
          </label>
        </div>
        <fieldset className="fieldset">
          <legend>Teams</legend>
          <div className="checks">
            {teams.map((t) => (
              <label key={t.id} className="check">
                <input
                  type="checkbox"
                  checked={Boolean(selected[t.id])}
                  onChange={(e) => setSelected((p) => ({ ...p, [t.id]: e.target.checked }))}
                />
                {t.name}
              </label>
            ))}
          </div>
        </fieldset>
        <div className="row">
          <button type="submit" className="btn primary" disabled={busy}>
            Save
          </button>
          <button type="button" className="btn ghost" onClick={onDone} disabled={busy}>
            Cancel
          </button>
        </div>
      </form>
    </div>
  );
}
