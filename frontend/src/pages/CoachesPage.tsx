import { FormEvent, useEffect, useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { apiFetch, apiJson, readApiError } from "../api/client";
import type { CatalogResponse, CoachMe, Paginated, Team } from "../api/types";
import { pageQuery } from "../api/types";
import { PaginationBar } from "../components/PaginationBar";

function toggleId(set: Set<number>, id: number): Set<number> {
  const next = new Set(set);
  if (next.has(id)) next.delete(id);
  else next.add(id);
  return next;
}

export function CoachesPage() {
  const { authMe } = useAuth();
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [teams, setTeams] = useState<Team[]>([]);
  const [coachesData, setCoachesData] = useState<Paginated<CoachMe> | null>(null);
  const [listPage, setListPage] = useState(1);
  const coaches = coachesData?.items ?? [];
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [notes, setNotes] = useState("");
  const [paymentTier, setPaymentTier] = useState("");
  const [createTeamIds, setCreateTeamIds] = useState<Set<number>>(new Set());

  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editNotes, setEditNotes] = useState("");
  const [editPaymentTier, setEditPaymentTier] = useState("");
  const [editTeamIds, setEditTeamIds] = useState<Set<number>>(new Set());

  const teamNameById = useMemo(() => {
    const m = new Map<number, string>();
    for (const t of teams) m.set(t.id, t.name);
    return m;
  }, [teams]);

  async function load() {
    setError(null);
    try {
      const [cat, tlist, pag] = await Promise.all([
        apiJson<CatalogResponse>("/api/v1/catalog"),
        apiJson<Team[]>("/api/v1/teams"),
        apiJson<Paginated<CoachMe>>(`/api/v1/coaches${pageQuery(listPage)}`),
      ]);
      setCatalog(cat);
      setTeams(tlist);
      setCoachesData(pag);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load coaches");
    }
  }

  useEffect(() => {
    if (authMe?.is_platform_admin) void load();
  }, [authMe?.is_platform_admin, listPage]);

  function startEdit(c: CoachMe) {
    setEditId(c.id);
    setEditName(c.name);
    setEditNotes(c.notes ?? "");
    setEditPaymentTier(c.payment_tier ?? "");
    setEditTeamIds(new Set(c.team_ids));
  }

  function cancelEdit() {
    setEditId(null);
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    const team_ids = [...createTeamIds];
    if (team_ids.length === 0) {
      setError("Select at least one team for the new coach.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiJson<CoachMe>("/api/v1/coaches", {
        method: "POST",
        body: JSON.stringify({
          name: name.trim(),
          email: email.trim(),
          notes: notes.trim() || null,
          payment_tier: paymentTier || null,
          team_ids,
        }),
      });
      setName("");
      setEmail("");
      setNotes("");
      setPaymentTier("");
      setCreateTeamIds(new Set());
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onSaveEdit(e: FormEvent) {
    e.preventDefault();
    if (editId == null) return;
    const team_ids = [...editTeamIds];
    if (team_ids.length === 0) {
      setError("Select at least one team.");
      return;
    }
    setBusy(true);
    setError(null);
    try {
      await apiJson<CoachMe>(`/api/v1/coaches/${editId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName.trim(),
          notes: editNotes.trim() || null,
          payment_tier: editPaymentTier || null,
          team_ids,
        }),
      });
      cancelEdit();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Update failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDeleteCoach(id: number) {
    if (!window.confirm("Delete this coach? Their person row is removed unless they are also an athlete. Events they created are deleted.")) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/coaches/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await readApiError(res));
      if (editId === id) cancelEdit();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  }

  function formatTeamList(ids: number[]): string {
    if (ids.length === 0) return "—";
    return ids.map((id) => teamNameById.get(id) ?? `#${id}`).join(", ");
  }

  if (!authMe?.is_platform_admin) {
    return (
      <div className="stack page">
        <h1>Coaches</h1>
        <p className="banner error">Platform admin only. Use a coach account or ask an admin for access.</p>
        <p className="muted">
          <Link to="/dashboard">Back to dashboard</Link>
        </p>
      </div>
    );
  }

  if (!catalog) {
    return (
      <div className="stack page">
        <h1>Coaches</h1>
        <p className="muted">Loading catalog…</p>
      </div>
    );
  }

  return (
    <div className="stack page">
      <h1>Coaches</h1>
      <p className="muted">
        Directory for all coach profiles. Link each person to Supabase via <code>auth_subject</code> or a{" "}
        <Link to="/admin/invites">coach invite</Link> (with a team). Each coach must belong to at least one team.
      </p>
      {error && <div className="banner error">{error}</div>}

      <section className="card">
        <h2>{editId != null ? "Edit coach" : "Add coach"}</h2>
        {editId != null ? (
          <form onSubmit={onSaveEdit} className="stack form-grid">
            <label>
              Name
              <input value={editName} onChange={(e) => setEditName(e.target.value)} required />
            </label>
            <label>
              Notes (optional)
              <input value={editNotes} onChange={(e) => setEditNotes(e.target.value)} />
            </label>
            <label>
              Subscription
              <select value={editPaymentTier} onChange={(e) => setEditPaymentTier(e.target.value)}>
                <option value="">—</option>
                {catalog.payment_tiers.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <fieldset className="stack" style={{ gridColumn: "1 / -1" }}>
              <legend>Teams</legend>
              {teams.length === 0 ? (
                <p className="muted">No teams yet. Create a team first.</p>
              ) : (
                teams.map((t) => (
                  <label key={t.id} className="row" style={{ gap: "0.5rem" }}>
                    <input
                      type="checkbox"
                      checked={editTeamIds.has(t.id)}
                      onChange={() => setEditTeamIds((s) => toggleId(s, t.id))}
                    />
                    <span>
                      {t.name} <span className="muted">({t.league ?? "—"} · {t.sport ?? "—"})</span>
                    </span>
                  </label>
                ))
              )}
            </fieldset>
            <div className="row" style={{ gridColumn: "1 / -1" }}>
              <button type="submit" className="btn primary" disabled={busy || teams.length === 0}>
                Save
              </button>
              <button type="button" className="btn ghost" onClick={cancelEdit} disabled={busy}>
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={onCreate} className="stack form-grid">
            <p className="muted" style={{ gridColumn: "1 / -1" }}>
              Creates a <code>persons</code> row and <code>coaches</code> row. Email must be unique.
            </p>
            <label>
              Name
              <input value={name} onChange={(e) => setName(e.target.value)} required />
            </label>
            <label>
              Email
              <input type="email" value={email} onChange={(e) => setEmail(e.target.value)} required />
            </label>
            <label>
              Notes (optional)
              <input value={notes} onChange={(e) => setNotes(e.target.value)} />
            </label>
            <label>
              Subscription
              <select value={paymentTier} onChange={(e) => setPaymentTier(e.target.value)}>
                <option value="">—</option>
                {catalog.payment_tiers.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <fieldset className="stack" style={{ gridColumn: "1 / -1" }}>
              <legend>Teams (required)</legend>
              {teams.length === 0 ? (
                <p className="muted">No teams yet. Create a team first.</p>
              ) : (
                teams.map((t) => (
                  <label key={t.id} className="row" style={{ gap: "0.5rem" }}>
                    <input
                      type="checkbox"
                      checked={createTeamIds.has(t.id)}
                      onChange={() => setCreateTeamIds((s) => toggleId(s, t.id))}
                    />
                    <span>
                      {t.name} <span className="muted">({t.league ?? "—"} · {t.sport ?? "—"})</span>
                    </span>
                  </label>
                ))
              )}
            </fieldset>
            <div className="row" style={{ gridColumn: "1 / -1" }}>
              <button type="submit" className="btn primary" disabled={busy || teams.length === 0}>
                {busy ? "Saving…" : "Create coach"}
              </button>
            </div>
          </form>
        )}
      </section>

      <section className="card">
        <h2>All coaches ({coachesData?.total ?? 0})</h2>
        {coaches.length === 0 ? (
          <p className="muted">No coaches yet. Add one above or run <code>python -m app.seed</code>.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Name</th>
                <th>Email</th>
                <th>Teams</th>
                <th>Linked</th>
                <th>Tier</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {coaches.map((c) => (
                <tr key={c.id}>
                  <td>{c.id}</td>
                  <td>{c.name}</td>
                  <td>{c.email}</td>
                  <td>{formatTeamList(c.team_ids ?? [])}</td>
                  <td>{c.auth_subject ? <span className="badge">Supabase</span> : <span className="muted">—</span>}</td>
                  <td>{c.payment_tier ?? "—"}</td>
                  <td className="actions">
                    <button type="button" className="btn small ghost" onClick={() => startEdit(c)} disabled={busy}>
                      Edit
                    </button>
                    <button type="button" className="btn small danger" onClick={() => void onDeleteCoach(c.id)} disabled={busy}>
                      Delete
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {coachesData && (
          <PaginationBar
            page={coachesData.page}
            pageSize={coachesData.page_size}
            total={coachesData.total}
            onPageChange={setListPage}
          />
        )}
      </section>
    </div>
  );
}
