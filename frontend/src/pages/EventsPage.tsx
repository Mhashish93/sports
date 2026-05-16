import { FormEvent, useCallback, useEffect, useMemo, useState } from "react";
import { useAuth } from "../auth/AuthProvider";
import { apiFetch, apiJson, readApiError } from "../api/client";
import type { CatalogResponse, EventRow, Paginated, Team } from "../api/types";
import { isPlayerOnlyAuth, pageQuery } from "../api/types";
import { PaginationBar } from "../components/PaginationBar";
import { formatMdYHmAmPm } from "../utils/datetimeDisplay";

function toDatetimeLocalValue(iso: string): string {
  const d = new Date(iso);
  const pad = (n: number) => String(n).padStart(2, "0");
  const y = d.getFullYear();
  const m = pad(d.getMonth() + 1);
  const day = pad(d.getDate());
  const h = pad(d.getHours());
  const min = pad(d.getMinutes());
  return `${y}-${m}-${day}T${h}:${min}`;
}

function fromDatetimeLocalValue(local: string): string {
  const d = new Date(local);
  return d.toISOString();
}

export function EventsPage() {
  const { authMe } = useAuth();
  const playerOnly = isPlayerOnlyAuth(authMe);
  const [page, setPage] = useState(1);
  const pageSize = 20;

  const [catalog, setCatalog] = useState<CatalogResponse | null>(null);
  const [teams, setTeams] = useState<Team[]>([]);
  const [evPage, setEvPage] = useState<Paginated<EventRow> | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [teamId, setTeamId] = useState<number | "">("");
  const [eventType, setEventType] = useState<"practice" | "competition">("practice");
  const [startsLocal, setStartsLocal] = useState(() => toDatetimeLocalValue(new Date().toISOString()));
  const [location, setLocation] = useState("Field 1");
  const [description, setDescription] = useState("");
  const [opponentTeamId, setOpponentTeamId] = useState<number | "">("");

  const teamNameById = useMemo(() => {
    const m = new Map<number, string>();
    for (const t of teams) m.set(t.id, t.name);
    return m;
  }, [teams]);

  const opponentOptions = useMemo(() => {
    if (teamId === "") return teams;
    return teams.filter((t) => t.id !== teamId);
  }, [teams, teamId]);

  const load = useCallback(async () => {
    setError(null);
    try {
      if (playerOnly) {
        const d = await apiJson<Paginated<EventRow>>(`/api/v1/events${pageQuery(page, pageSize)}`);
        setEvPage(d);
        setCatalog(null);
        setTeams([]);
        return;
      }
      const [cat, tlist, d] = await Promise.all([
        apiJson<CatalogResponse>("/api/v1/catalog"),
        apiJson<Team[]>("/api/v1/teams"),
        apiJson<Paginated<EventRow>>(`/api/v1/events${pageQuery(page, pageSize)}`),
      ]);
      setCatalog(cat);
      setTeams(tlist);
      setEvPage(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load data");
    }
  }, [playerOnly, page, pageSize]);

  useEffect(() => {
    if (!playerOnly && teams.length > 0 && teamId === "") {
      setTeamId(teams[0].id);
    }
  }, [playerOnly, teams, teamId]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    if (eventType !== "competition") setOpponentTeamId("");
  }, [eventType]);

  useEffect(() => {
    if (teamId !== "" && opponentTeamId !== "" && opponentTeamId === teamId) {
      setOpponentTeamId("");
    }
  }, [teamId, opponentTeamId]);

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    if (teamId === "") {
      setError("Pick a team.");
      return;
    }
    if (eventType === "competition") {
      if (opponentTeamId === "") {
        setError("Pick an opposing team.");
        return;
      }
      const opp = teams.find((t) => t.id === opponentTeamId);
      if (!opp || opp.id === teamId) {
        setError("Pick a valid opposing team.");
        return;
      }
    }
    setBusy(true);
    setError(null);
    try {
      const opponent =
        eventType === "competition" && opponentTeamId !== "" ? teams.find((t) => t.id === opponentTeamId) : undefined;
      const body: Record<string, unknown> = {
        team_id: teamId,
        event_type: eventType,
        starts_at: fromDatetimeLocalValue(startsLocal),
        location,
        description: description.trim() ? description.trim() : null,
        opposing_team: eventType === "competition" && opponent ? opponent.name : null,
      };
      await apiJson<EventRow>("/api/v1/events", {
        method: "POST",
        body: JSON.stringify(body),
      });
      setDescription("");
      setOpponentTeamId("");
      setPage(1);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Create failed");
    } finally {
      setBusy(false);
    }
  }

  async function onDelete(id: number) {
    if (!window.confirm("Delete this event?")) return;
    setBusy(true);
    setError(null);
    try {
      const res = await apiFetch(`/api/v1/events/${id}`, { method: "DELETE" });
      if (!res.ok) throw new Error(await readApiError(res));
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Delete failed");
    } finally {
      setBusy(false);
    }
  }

  if (!playerOnly && !catalog) {
    return (
      <div className="stack page">
        <h1>Events</h1>
        <p className="muted">Loading catalog…</p>
      </div>
    );
  }

  if (!evPage) {
    return (
      <div className="stack page">
        <h1>Events</h1>
        <p className="muted">Loading…</p>
      </div>
    );
  }

  const events = evPage.items;

  return (
    <div className="stack page">
      <h1>Events</h1>
      {playerOnly ? (
        <p className="muted">Events for teams you belong to.</p>
      ) : (
        <p className="muted">Creating an event emails athletes on that team (see Mailpit).</p>
      )}
      {error && <p className="banner error">{error}</p>}

      {!playerOnly && catalog && (
        <section className="card">
          <h2>New event</h2>
          <form onSubmit={onCreate} className="stack form-grid">
            <label>
              Team
              <select
                value={teamId === "" ? "" : String(teamId)}
                onChange={(e) => setTeamId(e.target.value ? Number(e.target.value) : "")}
                required
              >
                {teams.length === 0 ? <option value="">No teams</option> : null}
                {teams.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.name}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Type
              <select value={eventType} onChange={(e) => setEventType(e.target.value as "practice" | "competition")}>
                {catalog.event_types.map((o) => (
                  <option key={o.value} value={o.value}>
                    {o.label}
                  </option>
                ))}
              </select>
            </label>
            <label>
              Starts (local)
              <input type="datetime-local" value={startsLocal} onChange={(e) => setStartsLocal(e.target.value)} required />
            </label>
            <label>
              Location
              <input value={location} onChange={(e) => setLocation(e.target.value)} required />
            </label>
            <label>
              Description
              <textarea value={description} onChange={(e) => setDescription(e.target.value)} rows={2} />
            </label>
            {eventType === "competition" && (
              <label>
                Opposing team
                <select
                  value={opponentTeamId === "" ? "" : String(opponentTeamId)}
                  onChange={(e) => setOpponentTeamId(e.target.value ? Number(e.target.value) : "")}
                  required
                >
                  <option value="" disabled>
                    {opponentOptions.length ? "Select opponent" : "No other teams available"}
                  </option>
                  {opponentOptions.map((t) => (
                    <option key={t.id} value={t.id}>
                      {t.name}
                    </option>
                  ))}
                </select>
              </label>
            )}
            <button type="submit" className="btn primary" disabled={busy || teams.length === 0}>
              Create event
            </button>
          </form>
        </section>
      )}

      <section className="card">
        <h2>Upcoming &amp; recent</h2>
        {events.length === 0 ? (
          <p className="muted">No events yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>When</th>
                <th>Type</th>
                <th>Team</th>
                <th>Location</th>
                <th>Opponent</th>
                <th>Description</th>
                {!playerOnly && <th />}
              </tr>
            </thead>
            <tbody>
              {events.map((ev) => (
                <tr key={ev.id}>
                  <td>{formatMdYHmAmPm(ev.starts_at)}</td>
                  <td>{ev.event_type}</td>
                  <td>{ev.team_name?.trim() ? ev.team_name : teamNameById.get(ev.team_id) ?? ev.team_id}</td>
                  <td>{ev.location}</td>
                  <td className="muted">{ev.opposing_team?.trim() ? ev.opposing_team : "—"}</td>
                  <td
                    className="muted"
                    style={{ maxWidth: "22rem", whiteSpace: "pre-wrap", wordBreak: "break-word" }}
                  >
                    {ev.description?.trim() ? ev.description : "—"}
                  </td>
                  {!playerOnly && (
                    <td className="actions">
                      <button type="button" className="btn small danger" onClick={() => void onDelete(ev.id)} disabled={busy}>
                        Delete
                      </button>
                    </td>
                  )}
                </tr>
              ))}
            </tbody>
          </table>
        )}
        <PaginationBar page={evPage.page} pageSize={evPage.page_size} total={evPage.total} onPageChange={setPage} />
      </section>
    </div>
  );
}
