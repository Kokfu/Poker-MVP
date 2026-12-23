import { type FormEvent, useEffect, useState } from "react";
import { coachFetch, deviceToken, guessName, pairDevice } from "./device";
import { strays } from "./coachRecovery";
import "./CoachData.css";

type Device = { id: string; name: string; paired_at: string; last_used: string };
type Devices = { devices: Device[]; code_active: boolean };

/** Guest mode: enter the code from the host computer. */
export function PairThisDevice() {
  const [code, setCode] = useState("");
  const [name, setName] = useState(() => guessName(navigator.userAgent));
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const removed = !!deviceToken();

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true); setError("");
    try {
      await pairDevice(code, name);
      location.reload();
    } catch (problem) {
      setError(problem instanceof Error ? problem.message : "Pairing failed. Check the connection and try again.");
      setBusy(false);
    }
  }

  return <details className="pair-device" open={removed}>
    <summary>{removed ? "This device is no longer paired. Pair it again" : "Pair this device"}</summary>
    <p>For your own phone or tablet. Pairing lets it save hands and use opponent reads, Drills and My leaks.</p>
    <p>On the host computer, open <strong>Coach → Saved data → Pair a phone</strong> and enter the code here.</p>
    <form onSubmit={submit}>
      <label>Code
        <input className="pair-code-input" inputMode="numeric" autoComplete="off" maxLength={9} value={code}
          onChange={event => setCode(event.target.value)} placeholder="123 456" />
      </label>
      <label>Device name
        <input maxLength={40} value={name} onChange={event => setName(event.target.value)} />
      </label>
      <button className="primary" disabled={busy || code.replace(/\D/g, "").length !== 6}>{busy ? "Pairing…" : "Pair"}</button>
    </form>
    {error && <p className="error" role="alert">{error}</p>}
  </details>;
}

/** Hands in this browser that the current access cannot open. Shown so none disappears quietly. */
export function KeptHands({ target }: { target: string }) {
  const [items, setItems] = useState(() => strays(target));
  const [error, setError] = useState("");
  if (!items.length) return null;
  const guest = target === "guest";
  return <section className="kept-hands" aria-label="Hands kept on this device">
    <h3>{items.length} {items.length === 1 ? "hand" : "hands"} kept on this device</h3>
    <p>{guest ? "These were not confirmed as saved before this device stopped being paired. Pair it again to finish or save them."
      : "These belong to another Coach database, or to history that was erased on the host computer. They cannot be saved here."}</p>
    {error && <p className="error" role="alert">{error}</p>}
    <ul className="data-list">{items.map(({ slot, draft }) => <li key={slot.key}>
      <span>{draft ? <>
        <strong>{draft.spot.hero_cards.join(" ")}</strong>{draft.spot.board.length > 0 && ` · ${draft.spot.board.join(" ")}`}
        {draft.opponent && ` · ${draft.opponent}`}<br />
        <small>{draft.pending ? "Save unconfirmed" : "Unfinished"} · {new Date(draft.time).toLocaleString()}</small>
      </> : "Unreadable draft"}</span>
      <button type="button" className="secondary danger" onClick={() => {
        if (!confirm("Discard this hand from this device? A copy already saved in Coach stays there.")) return;
        if (slot.change() !== "ok") { setError("This hand changed in another tab or could not be removed. Reload."); return; }
        setItems(items.filter(item => item.slot !== slot));
      }}>Discard</button>
    </li>)}</ul>
  </section>;
}

async function request(path: string, method = "GET") {
  const response = await coachFetch("/api/coach/devices" + path, { method, redirect: "error", cache: "no-store" });
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "Request failed. Try again.");
  return body;
}

/** Host only: show a code, list the paired devices and remove them. */
export function PairedDevices() {
  const [devices, setDevices] = useState<Device[]>();
  const [code, setCode] = useState<{ code: string; end: number }>();
  const [left, setLeft] = useState(0);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    request("").then((body: Devices) => setDevices(body.devices)).catch(problem => setError(problem.message));
  }, []);

  useEffect(() => {
    if (!code) return;
    let active = true;
    const known = new Set(devices?.map(device => device.id));
    const clock = setInterval(() => setLeft(Math.max(0, Math.ceil((code.end - Date.now()) / 1000))), 500);
    const poll = setInterval(() => {
      request("").then((body: Devices) => {
        if (!active || body.code_active) return;
        const added = body.devices.find(device => !known.has(device.id));
        setDevices(body.devices);
        setCode(undefined);
        if (added) setNotice(`${added.name} is paired.`);
        else setError("That code expired or had too many wrong tries. Make a new one.");
      }).catch(() => { /* The next check tries again. */ });
    }, 1500);
    return () => { active = false; clearInterval(clock); clearInterval(poll); };
  }, [code]);

  async function run(action: () => Promise<void>) {
    setBusy(true); setError(""); setNotice("");
    try { await action(); }
    catch (problem) { setError(problem instanceof Error ? problem.message : "Request failed. Try again."); }
    finally { setBusy(false); }
  }

  const start = () => run(async () => {
    setDevices((await request("") as Devices).devices);
    const body: { code: string; seconds: number } = await request("/code", "POST");
    setLeft(body.seconds);
    setCode({ code: body.code, end: Date.now() + body.seconds * 1000 });
  });

  const remove = (path: string, question: string, done: string) => {
    if (!confirm(`${question} It becomes a guest at once. Hands it saved stay in Coach. Practice tables it has open will close, and the hand being played there is not saved.`)) return;
    void run(async () => {
      setDevices((await request(path, "DELETE") as Devices).devices);
      if (path.startsWith("?")) setCode(undefined);
      setNotice(done);
    });
  };

  return <section className="paired-devices" aria-labelledby="paired-title">
    <h4 id="paired-title">Paired devices</h4>
    <p>A paired phone can save hands and use opponent reads, history, Drills and My leaks. Exports, backups, erasing and this list stay on this computer.</p>
    {code ? <div className="pair-code">
      <p>On the phone, open Coach, tap <strong>Pair this device</strong> and enter:</p>
      <output aria-label="Pairing code">{code.code.slice(0, 3)} {code.code.slice(3)}</output>
      <p>Works once. {left > 0 ? `Expires in ${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}.` : "Expired."}</p>
      <button type="button" className="secondary" disabled={busy} onClick={() => run(async () => {
        await request("/code", "DELETE");
        setCode(undefined);
      })}>Cancel</button>
    </div> : <button type="button" className="primary" disabled={busy} onClick={start}>Pair a phone</button>}
    {notice && <p className="coach-notice" role="status">{notice}</p>}
    {error && <p className="error" role="alert">{error}</p>}
    {devices && (devices.length === 0 ? <p className="muted">No paired devices.</p> :
      <ul className="data-list">{devices.map(device => <li key={device.id}>
        <span>{device.name}<br /><small>Last used {new Date(device.last_used).toLocaleString()} · paired {new Date(device.paired_at).toLocaleDateString()}</small></span>
        <button type="button" className="secondary danger" disabled={busy} aria-label={`Remove ${device.name}`}
          onClick={() => remove("/" + device.id, `Remove ${device.name}?`, `${device.name} was removed.`)}>Remove</button>
      </li>)}</ul>)}
    {devices && devices.length > 1 && <button type="button" className="secondary danger" disabled={busy}
      onClick={() => remove("?confirm=remove-all", `Remove all ${devices.length} devices?`, "All devices were removed.")}>Remove all devices</button>}
  </section>;
}
