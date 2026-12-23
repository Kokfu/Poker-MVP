import { useEffect, useRef, useState } from "react";
import { eraseHand, eraseLocal, recover, type SavedHand } from "./coachRecovery";
import { access, coachFetch } from "./device";
import { PairedDevices } from "./Pairing";
import "./CoachData.css";

type Storage = { path: string; size_bytes: number; hands: number; opponents: number };
type Backups = { folder: string; keep: number; error?: string; items: { id: string; time: number; bytes: number }[] };
type Preview = { preview: string; add: number; skip: number; opponents: number; total: number };
type Props = { target: string; opponents: { name: string; hands: number }[]; onChanged: () => void };

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}

async function request(path: string, method = "GET", body?: File) {
  const response = await coachFetch("/api/coach/" + path, { method, body, redirect: "error", cache: "no-store" });
  if (!response.ok) {
    const message = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof message === "string" ? message : "Request failed. Refresh to check the current history.");
  }
  return response;
}

export default function CoachData({ target, opponents, onChanged }: Props) {
  const [storage, setStorage] = useState<Storage>();
  const [backups, setBackups] = useState<Backups>();
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [history, setHistory] = useState<{ name: string; hands: SavedHand[] }>();
  const [preview, setPreview] = useState<Preview & { path: string; file?: File; label: string }>();
  const drafts = recover(target);
  const feedback = useRef<HTMLDivElement>(null);
  const previewPanel = useRef<HTMLElement>(null);
  useEffect(() => {
    if (error || notice) feedback.current?.scrollIntoView({ block: "nearest" });
    if (preview) previewPanel.current?.scrollIntoView({ block: "nearest" });
  }, [error, notice, preview]);

  async function load() {
    setStorage(await (await request("storage")).json());
    setBackups(await (await request("backups")).json());
  }

  useEffect(() => { load().catch(problem => setError(problem.message)); }, []);

  async function run(action: () => Promise<void>) {
    setBusy(true); setError(""); setNotice(""); setPreview(undefined);
    try {
      if (await access() !== target) throw new Error("Database changed. Reload to see the current history.");
      await action();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Request unconfirmed. Refresh to check history.");
    } finally { setBusy(false); }
  }

  async function download() {
    const blob = await (await request("export")).blob();
    const link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "coach-history.json";
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 30000);
    setNotice("Download requested. Keep this file private.");
  }

  async function inspect(path: string, label: string, file?: File) {
    if (file && file.size > 16 * 1024 * 1024) throw new Error("Choose a Coach JSON file of at most 16 MiB.");
    const counts = await (await request(path, "POST", file)).json();
    setPreview({ ...counts, path, file, label });
  }

  async function merge() {
    if (!preview) return;
    const result: Preview = await (await request(preview.path + "?confirm=" + preview.preview, "POST", preview.file)).json();
    setNotice(`Added ${result.add} ${result.add === 1 ? "hand" : "hands"}. Skipped ${result.skip} already saved. Profiles updated.`);
    setHistory(undefined);
    onChanged();
    await load();
  }

  function erase(name?: string, count = storage?.hands) {
    const scope = name ? `${count} hands and browser drafts for ${name}` : `all ${count} Coach hands, profiles and browser drafts for this database`;
    const confirmText = name ?? "ERASE ALL";
    if (window.prompt(`Permanently erase ${scope} and ALL previous managed backups? Other browsers and downloaded copies are separate. Type ${confirmText} to confirm.`) !== confirmText) return;
    run(async () => {
      await request(name ? "opponent?name=" + encodeURIComponent(name) : "hands?confirm=delete-all", "DELETE");
      if (!eraseLocal(target, name)) alert("History erased. Clear this browser’s site data to remove any remaining drafts.");
      location.reload();
    });
  }

  return <div className="coach-data" aria-busy={busy}>
    <h3>Saved data</h3>
    {storage && <dl className="stat-row">
      <div><dt>Hands</dt><dd>{storage.hands}</dd></div>
      <div><dt>Opponents</dt><dd>{storage.opponents}</dd></div>
      <div><dt>Size</dt><dd>{formatBytes(storage.size_bytes)}</dd></div>
      <div className="stat-wide"><dt>Database on this computer</dt><dd><code>{storage.path}</code></dd></div>
    </dl>}
    <p className="muted">A synced folder such as OneDrive can copy your database. Exports and backups contain private names and cards in plain text.</p>
    <div ref={feedback}>
      {busy && <p role="status">Checking Coach data…</p>}
      {notice && <p className="coach-notice" role="status">{notice}</p>}
      {error && <p className="error" role="alert">{error}</p>}
    </div>
    <PairedDevices />
    <div className="recovery-grid">
      <section>
        <h4>Move saved hands</h4>
        <p>Coach JSON includes saved hands and opponent profiles. Import checks every hand before merging. Up to 10,000 hands and 16 MiB.</p>
        <button className="secondary" disabled={busy || !storage?.hands} onClick={() => run(download)}>Export JSON</button>
        <label>Preview a Coach export
          <input type="file" accept=".json,application/json" disabled={busy} onChange={e => {
            const file = e.currentTarget.files?.[0];
            e.currentTarget.value = "";
            if (file) run(() => inspect("import", file.name, file));
          }} />
        </label>
        <h4>Browser drafts</h4>
        <p>{drafts.error ? "Storage unavailable. Clear this browser’s site data to remove local drafts." :
          `${drafts.items.length} for this database. Reload Coach to resume or discard individually.`}</p>
        <button disabled={busy || !drafts.items.length} className="secondary danger" onClick={() => {
          if (!confirm("Discard all drafts and retries for this database in this browser? Saved hands stay.")) return;
          if (drafts.items.map(item => item.slot.change()).some(status => status !== "ok")) alert("Some drafts changed or could not be removed. Reload to check.");
          location.reload();
        }}>Discard drafts</button>
      </section>
      <section>
        <h4>Local SQLite backups</h4>
        <p>Coach backs up the first save, then the next save after 15 minutes. The latest {backups?.keep ?? 5} copies include drills. Restore merges missing Coach hands only.</p>
        {backups?.error && <p className="error" role="alert">{backups.error}</p>}
        <details><summary>Backup folder</summary><code>{backups?.folder ?? "Unavailable"}</code></details>
        <div className="coach-action-row">
          <button disabled={busy || !storage?.hands} className="secondary" onClick={() => run(async () => {
            setBackups(await (await request("backups", "POST")).json());
            setNotice("Backup created and verified.");
          })}>Back up now</button>
          <button disabled={busy || !backups?.items.length} className="secondary danger" onClick={() => {
            if (confirm("Delete all managed backups? Live history stays. New saves will start backups again.")) run(async () => {
              setBackups(await (await request("backups?confirm=delete-backups", "DELETE")).json());
              setNotice("Managed backups erased.");
            });
          }}>Delete backups</button>
        </div>
        <ul className="data-list">{backups?.items.map(item => {
          const date = new Date(item.time).toLocaleString();
          return <li key={item.id}><span>{date}<br /><small>{formatBytes(item.bytes)}</small></span>
            <button className="secondary" disabled={busy} onClick={() => run(() => inspect("backups/" + item.id + "/restore", date))}>Preview restore</button>
          </li>;
        })}</ul>
      </section>
    </div>
    {preview && <section className="merge-preview" role="status" ref={previewPanel}>
      <h4>Verified · {preview.label}</h4>
      <p>Add {preview.add} {preview.add === 1 ? "hand" : "hands"} across {preview.opponents} {preview.opponents === 1 ? "opponent" : "opponents"}. Skip {preview.skip} already saved. You’ll have {preview.total} {preview.total === 1 ? "hand" : "hands"}. Existing hands stay.</p>
      <div className="coach-action-row">
        <button className="primary" disabled={busy || !preview.add} onClick={() => run(merge)}>{preview.file ? "Confirm import" : "Confirm restore"}</button>
        <button className="secondary" onClick={() => setPreview(undefined)}>Cancel</button>
      </div>
    </section>}
    <h4>Erase saved hands</h4>
    <p>Erasing hands removes all previous backups. Coach then tries to back up any hands left. Downloads, synced copies, drills and drafts in other browsers are separate.</p>
    <ul className="data-list">{opponents.map(item => (
      <li key={item.name}>
        <span>{item.name} · {item.hands} {item.hands === 1 ? "hand" : "hands"}</span>
        <button className="secondary" disabled={busy} aria-expanded={history?.name === item.name} onClick={() => {
          if (history?.name === item.name) { setHistory(undefined); return; }
          run(async () => {
            const response = await request("opponent/hands?name=" + encodeURIComponent(item.name));
            setHistory({ name: item.name, hands: await response.json() });
          });
        }}>{history?.name === item.name ? "Hide hands" : "View hands"}</button>
        <button className="secondary danger" disabled={busy} onClick={() => erase(item.name, item.hands)}>Erase opponent</button>
        {history?.name === item.name && <ul className="data-list saved-hand-list">
          {history.hands.map(hand => <li key={hand.id}>
            <span>#{hand.id} · {hand.spot.hero_cards.join(" ")} · {hand.spot.board.join(" ")}<br />
              <small>{new Date(hand.created_at).toLocaleString()}</small></span>
            <button className="secondary danger" disabled={busy} onClick={() => run(async () => {
              if (await eraseHand(target, item.name, hand)) location.reload();
            })}>Erase hand</button>
          </li>)}
        </ul>}
      </li>
    ))}</ul>
    <button className="danger-solid" disabled={busy || !storage} onClick={() => erase()}>Erase all Coach history</button>
  </div>;
}
