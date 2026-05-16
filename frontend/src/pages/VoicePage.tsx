import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { useAuth } from "../auth/AuthProvider";
import { apiFetch, apiJson, readApiError } from "../api/client";
import type { Paginated, VoiceJob } from "../api/types";
import { pageQuery } from "../api/types";
import { PaginationBar } from "../components/PaginationBar";
import { formatMdYHmAmPm } from "../utils/datetimeDisplay";

function pickMime(): string {
  const cands = ["audio/webm;codecs=opus", "audio/webm", "video/webm"];
  for (const c of cands) {
    if (typeof MediaRecorder !== "undefined" && MediaRecorder.isTypeSupported(c)) return c;
  }
  return "";
}

export function VoicePage() {
  const { authMe, authMeError } = useAuth();
  const [jobsData, setJobsData] = useState<Paginated<VoiceJob> | null>(null);
  const [listPage, setListPage] = useState(1);
  const jobs = jobsData?.items ?? [];
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [retryingId, setRetryingId] = useState<number | null>(null);
  const [recording, setRecording] = useState(false);
  const [recordElapsedSec, setRecordElapsedSec] = useState(0);
  const chunksRef = useRef<BlobPart[]>([]);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const streamRef = useRef<MediaStream | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const d = await apiJson<Paginated<VoiceJob>>(`/api/v1/voice-jobs${pageQuery(listPage)}`);
      setJobsData(d);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load voice jobs");
    }
  }, [listPage]);

  useEffect(() => {
    void load();
  }, [load]);

  useEffect(() => {
    return () => {
      streamRef.current?.getTracks().forEach((t) => t.stop());
    };
  }, []);

  useEffect(() => {
    if (!recording) {
      setRecordElapsedSec(0);
      return;
    }
    setRecordElapsedSec(0);
    const id = window.setInterval(() => {
      setRecordElapsedSec((s) => s + 1);
    }, 1000);
    return () => window.clearInterval(id);
  }, [recording]);

  function formatElapsed(totalSec: number) {
    const m = Math.floor(totalSec / 60);
    const s = totalSec % 60;
    return `${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`;
  }

  async function startRecording() {
    setError(null);
    if (!navigator.mediaDevices?.getUserMedia) {
      setError("Microphone not supported in this browser.");
      return;
    }
    const mime = pickMime();
    if (!mime) {
      setError("No supported recording format (try Chrome or Edge).");
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      streamRef.current = stream;
      chunksRef.current = [];
      const mr = new MediaRecorder(stream, { mimeType: mime });
      mediaRecorderRef.current = mr;
      mr.ondataavailable = (ev) => {
        if (ev.data.size > 0) chunksRef.current.push(ev.data);
      };
      mr.start();
      setRecording(true);
    } catch {
      setError("Microphone permission denied or unavailable.");
    }
  }

  async function stopAndUpload() {
    const mr = mediaRecorderRef.current;
    if (!mr || mr.state === "inactive") {
      setRecording(false);
      return;
    }
    setBusy(true);
    setError(null);
    await new Promise<void>((resolve) => {
      mr.onstop = () => resolve();
      mr.stop();
    });
    streamRef.current?.getTracks().forEach((t) => t.stop());
    streamRef.current = null;
    mediaRecorderRef.current = null;

    try {
      const blob = new Blob(chunksRef.current, { type: mr.mimeType || "audio/webm" });
      chunksRef.current = [];
      const form = new FormData();
      form.append("file", blob, "recording.webm");
      const res = await apiFetch("/api/v1/voice-jobs", { method: "POST", body: form });
      if (!res.ok) throw new Error(await readApiError(res));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Upload failed");
    } finally {
      setRecording(false);
      setBusy(false);
    }
  }

  function canRetryStatus(status: string) {
    return status === "pending" || status === "queued" || status === "failed";
  }

  async function retryJob(id: number) {
    setError(null);
    setRetryingId(id);
    try {
      const res = await apiFetch(`/api/v1/voice-jobs/${id}/retry`, { method: "POST" });
      if (!res.ok) throw new Error(await readApiError(res));
      await load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Retry failed");
    } finally {
      setRetryingId(null);
    }
  }

  if (authMeError || !authMe) {
    return (
      <div className="stack page">
        <h1>Voice memos</h1>
        <p className="banner error">{authMeError?.message ?? "Profile unavailable."}</p>
        <p className="muted">
          <Link to="/dashboard">Back to dashboard</Link>
        </p>
      </div>
    );
  }

  if (!authMe.coach_id) {
    return (
      <div className="stack page">
        <h1>Voice memos</h1>
        <p className="banner error">Coach profile required. Accept a coach invite or link your account.</p>
        <p className="muted">
          <Link to="/dashboard">Back to dashboard</Link>
        </p>
      </div>
    );
  }

  return (
    <div className="stack page">
      <h1>Voice memos</h1>
      <p className="muted">
        Record a short memo; it is stored on the server and tracked as a job. With Redis + workers, status moves to{" "}
        <code>queued</code> then <code>completed</code> or <code>failed</code> (see <code>last_error</code> when failed).
        Use <strong>Retry</strong> to send the same file to the AI queue again.
      </p>
      {error && <p className="banner error">{error}</p>}

      <section className="card">
        <h2>Record</h2>
        <div className="row">
          {!recording ? (
            <button type="button" className="btn primary" onClick={() => void startRecording()} disabled={busy}>
              Start recording
            </button>
          ) : (
            <button type="button" className="btn danger" onClick={() => void stopAndUpload()} disabled={busy}>
              {busy ? "Uploading…" : "Stop & upload"}
            </button>
          )}
        </div>
        {recording && !busy && (
          <div className="recording-live" role="status" aria-live="polite">
            <span className="recording-dot" aria-hidden />
            <span>Microphone is on — speak your memo, then stop &amp; upload.</span>
            <span className="recording-meta">{formatElapsed(recordElapsedSec)}</span>
          </div>
        )}
        {recording && busy && (
          <p className="banner warn mt" role="status">
            Uploading your recording…
          </p>
        )}
      </section>

      <section className="card">
        <h2>Your jobs ({jobsData?.total ?? 0})</h2>
        {jobs.length === 0 ? (
          <p className="muted">No uploads yet.</p>
        ) : (
          <table className="table">
            <thead>
              <tr>
                <th>ID</th>
                <th>Status</th>
                <th>Last error / note</th>
                <th>Storage</th>
                <th>Created</th>
                <th></th>
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td>{j.id}</td>
                  <td>
                    <span className="badge">{j.status}</span>
                  </td>
                  <td className="muted" style={{ maxWidth: "28rem", whiteSpace: "pre-wrap", wordBreak: "break-word" }}>
                    {j.last_error ?? "—"}
                  </td>
                  <td>
                    <code>
                      {j.bucket}/{j.object_key}
                    </code>
                  </td>
                  <td>{formatMdYHmAmPm(j.created_at)}</td>
                  <td>
                    {canRetryStatus(j.status) ? (
                      <button
                        type="button"
                        className="btn"
                        disabled={retryingId !== null || busy}
                        onClick={() => void retryJob(j.id)}
                      >
                        {retryingId === j.id ? "Retrying…" : "Retry"}
                      </button>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {jobsData && (
          <PaginationBar
            page={jobsData.page}
            pageSize={jobsData.page_size}
            total={jobsData.total}
            onPageChange={setListPage}
          />
        )}
      </section>
    </div>
  );
}
