import { FormEvent, useEffect, useMemo, useState } from "react";
import { apiFetch, apiJson, readApiError } from "../api/client";
import type { CatalogResponse, Team } from "../api/types";

export function TeamsPage() {
  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [teams, setTeams] = useState<Team[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [name, setName] = useState("");
  const [league, setLeague] = useState("");
  const [sport, setSport] = useState("");

  const [editId, setEditId] = useState<number | null>(null);
  const [editName, setEditName] = useState("");
  const [editLeague, setEditLeague] = useState("");
  const [editSport, setEditSport] = useState("");

  const leagueValues = useMemo(() => new Set(catalog?.leagues.map((o) => o.value) ?? []), [catalog]);
  const sportValues = useMemo(() => new Set(catalog?.sports.map((o) => o.value) ?? []), [catalog]);

  async function load() {
    setError(null);
    try {
      const [cat, list] = await Promise.all([
        apiJson<CatalogResponse>("/api/v1/catalog"),
        apiJson<Team[]>("/api/v1/teams"),
      ]);
      setCatalog(cat);
      setTeams(list);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load teams");
    }
  }

  useEffect(() => {
    void load();
  }, []);

  function startEdit(t: Team) {
    setEditId(t.id);
    setEditName(t.name);
    setEditLeague(t.league ?? catalog?.leagues[0]?.value ?? "");
    setEditSport(t.sport ?? catalog?.sports[0]?.value ?? "");
  }

  function cancelEdit() {
    setEditId(null);
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await apiJson<Team>("/api/v1/teams", {
        method: "POST",
        body: JSON.stringify({
          name,
          league,
          sport,
        }),
      });
      setName("");
      setLeague("");
      setSport("");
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
    setBusy(true);
    setError(null);
    try {
      await apiJson<Team>(`/api/v1/teams/${editId}`, {
        method: "PATCH",
        body: JSON.stringify({
          name: editName,
          league: editLeague,
          sport: editSport,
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

  async function onDelete(id: number) {
    if (!window.confirm("Delete this team? Events and links may be affected.")) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/teams/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await readApiError(res));
      if (editId === id) cancelEdit();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  }

  if (!catalog) {
    return (
      <div className="stack page">
        <h1>Teams</h1>
        {error && <p className="banner error">{error}</p>}
        <p className="muted">Loading catalog…</p>
      </div>
    );
  }

  return (
    <div className="stack page">
      <h1>Teams</h1>
      {error && <p className="banner error">{error}</p>}

      <section className="card">
        <h2>{editId != null ? "Edit team" : "New team"}</h2>
        {editId != null ? (
          <form onSubmit={onSaveEdit} className="stack form-grid">
            <label>
              Name
              <input value={editName} onChange={(e) => setEditName(e.target.value)} required />
            </label>
            <label>
              League
              <select value={editLeague} onChange={(e) => setEditLeague(e.target.value)} required>
                <option value="" disabled>
                  Select league
                </option>
                {editLeague && !leagueValues.has(editLeague) ? (
                  <option value={editLeague}>{editLeague} (legacy — pick a catalog value)</option>
                ) : null}
                {catalog.leagues.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Sport
              <select value={editSport} onChange={(e) => setEditSport(e.target.value)} required>
                <option value="" disabled>
                  Select sport
                </option>
                {editSport && !sportValues.has(editSport) ? (
                  <option value={editSport}>{editSport} (legacy — pick a catalog value)</option>
                ) : null}
                {catalog.sports.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <div className="row">
              <button type="submit" className="btn primary" disabled={busy}>
                Save
              </button>
              <button type="button" className="btn ghost" onClick={cancelEdit} disabled={busy}>
                Cancel
              </button>
            </div>
          </form>
        ) : (
          <form onSubmit={onCreate} className="stack form-grid">
            <label>
              Name
              <input value={name} onChange={(e) => setName(e.target.value)} required />
            </label>
            <label>
              League
              <select value={league} onChange={(e) => setLeague(e.target.value)} required>
                <option value="" disabled>
                  Select league
                </option>
                {catalog.leagues.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Sport
              <select value={sport} onChange={(e) => setSport(e.target.value)} required>
                <option value="" disabled>
                  Select sport
                </option>
                {catalog.sports.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <button type="submit" className="btn primary" disabled={busy}>
              Create team
            </button>
          </form>
        )}
      </section>

      <section className="card">
        <h2>Your teams</h2>
        {teams.length === 0 ? (
          <p className="muted">No teams yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>Name</th>
                <th>League</th>
                <th>Sport</th>
                <th />
              </tr>
            </thead>
            <tbody>
              {teams.map((t) => (
                <tr key={t.id}>
                  <td>{t.name}</td>
                  <td>{t.league ?? "—"}</td>
                  <td>{t.sport ?? "—"}</td>
                  <td className="actions">
                    <button type="button" className="btn small ghost" onClick={() => startEdit(t)} disabled={busy}>
                      Edit
                    </button>
                    <button type="button" className="btn small danger" onClick={() => void onDelete(t.id)} disabled={busy}>
                      Delete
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
