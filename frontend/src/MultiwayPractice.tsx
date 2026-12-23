import { useCallback, useEffect, useLayoutEffect, useRef, useState } from "react";
import { isTypingTarget, PlayingCard } from "./CardInput";
import "./multiway-practice.css";
import { coachFetch } from "./device";

type Action = "fold" | "check" | "call" | "bet" | "raise" | "all_in";
type Baseline = "tight" | "equity" | "legal-random";
type Seat = { stack: number; street_commitment: number; status: "active" | "folded" | "all_in" };
type Layer = { amount: number; contributors: number[] };
type Award = { layer: Layer; awards: [number, number][]; refund_to: number | null };
type Legal = {
  actions: Action[];
  call_price: number;
  min_target: number | null;
  max_target: number | null;
};
type Table = {
  hand: number;
  revision: number;
  state: {
    seats: Seat[];
    board: string[];
    actor: number | null;
    button: number;
    small_blind_seat: number;
    big_blind_seat: number;
    street: "preflop" | "flop" | "turn" | "river";
    end: "fold" | "showdown" | null;
  };
  pot: number;
  layers: Layer[];
  your_cards: string[];
  revealed: [number, string[]][];
  legal: Legal;
  result: { net: number[]; layers: Award[] } | null;
  bots: Baseline[];
  remaining_ms: number | null;
  last_action_timed_out: boolean;
};

const API = "/api/practice/multiway/table";
const STORAGE = "poker.multiway.seat";
const BOT_LABEL: Record<Baseline, string> = { tight: "Tight", equity: "Equity", "legal-random": "Legal random" };
const ACTION_LABEL: Record<Action, string> = { fold: "Fold", check: "Check", call: "Call", bet: "Bet", raise: "Raise to", all_in: "All-in" };
const ACTION_KEY: Record<Action, string> = { fold: "F", check: "C", call: "C", bet: "B", raise: "B", all_in: "A" };
const SLOTS = [
  ["hero", "left", "right"],
  ["hero", "left", "top", "right"],
  ["hero", "lower-left", "upper-left", "upper-right", "lower-right"],
  ["hero", "lower-left", "left", "top", "right", "lower-right"],
];

const sized = (action: Action) => action === "bet" || action === "raise";

export function shortcut(key: string, actions: readonly Action[]): Action | undefined {
  return actions.find(action => ACTION_KEY[action] === key.toUpperCase());
}

export function totalTarget(raw: string, min: number | null, max: number | null): number | undefined {
  const target = Number(raw);
  if (!/^\d+$/.test(raw) || !Number.isSafeInteger(target) || min === null || max === null) return undefined;
  return target >= min && target <= max ? target : undefined;
}

function savedKey(): string {
  try {
    const key = sessionStorage.getItem(STORAGE) ?? "";
    return /^[A-Za-z0-9_-]{43}$/.test(key) ? key : "";
  } catch {
    return "";
  }
}

const chips = (amount: number) => amount.toLocaleString();
const seatName = (seat: number) => seat === 0 ? "You" : `Bot ${seat}`;
const layerName = (layer: Layer, index: number) => layer.contributors.length === 1 ? "Uncalled" : index === 0 ? "Main pot" : `Side pot ${index}`;

function TableFelt({ table }: { table: Table }) {
  const { state } = table;
  const shown = new Map(table.revealed);
  const positions = SLOTS[state.seats.length - 3];
  const pot = table.result
    ? table.result.layers.reduce((sum, layer) => sum + (layer.refund_to === null ? layer.layer.amount : 0), 0)
    : table.pot;
  return (
    <div className="mw-felt" role="group" aria-label={`${state.seats.length}-seat table`}>
      <div className="mw-community">
        <span className="mw-street">{state.street}</span>
        <div className="mw-board" aria-label="Community cards">
          {Array.from({ length: 5 }, (_, index) => {
            const card = state.board[index];
            return card ? <PlayingCard key={card} card={card} size="sm" /> : <span key={index} className="mw-card-slot" aria-hidden="true" />;
          })}
        </div>
        <span className="mw-pot">Pot <strong>{chips(pot)}</strong></span>
      </div>
      {state.seats.map((seat, index) => {
        const cards = index === 0 ? table.your_cards : shown.get(index);
        return (
          <div key={index} className={`mw-chair mw-chair--${positions[index]}${state.actor === index ? " mw-chair--acting" : ""}${seat.status === "folded" ? " mw-chair--folded" : ""}`}>
            <div className="mw-chair-heading">
              <strong>{seatName(index)}</strong>
              {state.button === index && <span className="mw-position" aria-label="Dealer button">D</span>}
              {state.small_blind_seat === index && <span className="mw-position" aria-label="Small blind">SB</span>}
              {state.big_blind_seat === index && <span className="mw-position" aria-label="Big blind">BB</span>}
            </div>
            {index > 0 && <span className="mw-policy">{BOT_LABEL[table.bots[index - 1]]}</span>}
            <span aria-label={`Stack ${chips(seat.stack)}`}>{chips(seat.stack)}</span>
            {seat.street_commitment > 0 && <span className="mw-wager">Bet {chips(seat.street_commitment)}</span>}
            {seat.status !== "active" && <span className="mw-seat-status">{seat.status === "folded" ? "Folded" : "All-in"}</span>}
            {state.actor === index && <span className="mw-seat-status">{index === 0 ? "Your turn" : "Acting"}</span>}
            {cards && <div className="mw-hole" aria-label={index === 0 ? "Your cards" : `${seatName(index)} showdown cards`}>
              {cards.map(card => <PlayingCard key={card} card={card} size="sm" />)}
            </div>}
          </div>
        );
      })}
    </div>
  );
}

export default function MultiwayPractice() {
  const [key, setKey] = useState(savedKey);
  const [table, setTable] = useState<Table>();
  const [count, setCount] = useState(6);
  const [turnSeconds, setTurnSeconds] = useState("20");
  const [roster, setRoster] = useState<Baseline[]>(["tight", "equity", "legal-random", "tight", "equity"]);
  const [amount, setAmount] = useState("");
  const [notice, setNotice] = useState("");
  const [pending, setPending] = useState(false);
  const [clock, setClock] = useState<{ end: number; seconds: number }>();
  const inFlight = useRef(false);
  const expired = useRef(false);
  const acceptedRevision = useRef<number | undefined>(undefined);

  const accept = useCallback((next: Table) => {
    setTable(next);
    if (acceptedRevision.current !== next.revision) setAmount(next.legal.min_target?.toString() ?? "");
    acceptedRevision.current = next.revision;
    expired.current = false;
    setClock(next.remaining_ms === null ? undefined : {
      end: performance.now() + next.remaining_ms,
      seconds: Math.ceil(next.remaining_ms / 1_000),
    });
  }, []);

  const forget = useCallback(() => {
    acceptedRevision.current = undefined;
    setKey("");
    setTable(undefined);
    setClock(undefined);
    try { sessionStorage.removeItem(STORAGE); } catch { /* Storage is optional. */ }
  }, []);

  const send = useCallback(async (method: "GET" | "POST" | "DELETE", path = "", data?: object) => {
    if (inFlight.current) return;
    inFlight.current = true;
    setPending(true);
    setNotice("");
    const headers = new Headers();
    if (key) headers.set("Authorization", `Bearer ${key}`);
    if (data) headers.set("Content-Type", "application/json");
    try {
      const response = await coachFetch(API + path, { method, headers, body: data ? JSON.stringify(data) : undefined, cache: "no-store" });
      if (response.status === 404 && key) {
        forget();
        throw new Error("That table has expired.");
      }
      if (response.status === 409 && key) {
        const latest = await coachFetch(API, { headers, cache: "no-store" });
        if (latest.ok) accept(await latest.json());
      }
      if (!response.ok) {
        const problem = await response.json();
        throw new Error(typeof problem.detail === "string" ? problem.detail : "Check the practice settings or action.");
      }
      if (method === "DELETE") {
        forget();
      } else if (!key) {
        const opened: { key: string; table: Table } = await response.json();
        try { sessionStorage.setItem(STORAGE, opened.key); } catch { /* Storage is optional. */ }
        setKey(opened.key);
        accept(opened.table);
      } else {
        accept(await response.json());
      }
    } catch (error) {
      setNotice(error instanceof Error ? error.message : "Practice request failed.");
    } finally {
      inFlight.current = false;
      setPending(false);
    }
  }, [accept, forget, key]);

  useEffect(() => {
    if (key && !table) void send("GET");
  }, [key, send, table]);

  const deadline = clock?.end;
  useEffect(() => {
    if (deadline === undefined) return;
    const interval = window.setInterval(() => {
      const seconds = Math.max(0, Math.ceil((deadline - performance.now()) / 1_000));
      setClock(current => current?.end === deadline && current.seconds !== seconds ? { end: deadline, seconds } : current);
      if (seconds === 0 && !inFlight.current && !expired.current) {
        expired.current = true;
        void send("GET");
      }
    }, 125);
    return () => window.clearInterval(interval);
  }, [deadline, send]);

  const target = table ? totalTarget(amount, table.legal.min_target, table.legal.max_target) : undefined;
  const play = useCallback((action: Action) => {
    if (!table?.legal.actions.includes(action) || (deadline !== undefined && performance.now() >= deadline)) return;
    if (sized(action) && target === undefined) return;
    void send("POST", "/action", { revision: table.revision, action, ...(sized(action) ? { amount: target } : {}) });
  }, [deadline, send, table, target]);

  useLayoutEffect(() => {
    if (!table || table.result) return;
    const onKey = (event: KeyboardEvent) => {
      if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey || event.isComposing ||
          event.repeat || isTypingTarget(event.target) || inFlight.current) return;
      const action = shortcut(event.key, table.legal.actions);
      if (!action) return;
      event.preventDefault();
      play(action);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [play, table]);

  const timer = totalTarget(turnSeconds, 1, 120);
  return (
    <section className="panel mw-practice" aria-labelledby="mw-heading">
      <header className="mw-header">
        <div>
          <h2 id="mw-heading">6-max practice</h2>
          <p className="muted">Play chips · 25/50 blinds · 5,000 starting stack · hands stay out of Coach</p>
        </div>
        {table && <button type="button" className="secondary" disabled={pending} onClick={() => void send("DELETE")}>Close table</button>}
      </header>
      {notice && <p className="error" role="alert">{notice}</p>}
      {!key && (
        <form className="mw-settings" onSubmit={event => {
          event.preventDefault();
          if (timer !== undefined) void send("POST", "", { seats: count, turn_seconds: timer, bots: roster.slice(0, count - 1) });
        }}>
          <label>Table size
            <select value={count} onChange={event => setCount(Number(event.target.value))}>
              {[3, 4, 5, 6].map(size => <option key={size} value={size}>{size} seats</option>)}
            </select>
          </label>
          <label>Seconds per turn
            <input inputMode="numeric" value={turnSeconds} onChange={event => setTurnSeconds(event.target.value)} />
          </label>
          {roster.slice(0, count - 1).map((policy, index) => (
            <label key={index}>Bot {index + 1}
              <select value={policy} onChange={event => {
                const next = event.target.value as Baseline;
                setRoster(current => current.map((value, position) => position === index ? next : value));
              }}>
                {Object.entries(BOT_LABEL).map(([name, label]) => <option key={name} value={name}>{label}</option>)}
              </select>
            </label>
          ))}
          <button type="submit" className="primary" disabled={pending || timer === undefined}>Start table</button>
        </form>
      )}
      {key && !table && <p role="status">Opening table… <button type="button" className="secondary" disabled={pending} onClick={() => void send("GET")}>Refresh</button></p>}
      {table && (
        <>
          <div className="mw-hand-header">
            <strong>Hand {table.hand}</strong>
            {clock && <span aria-label="Seconds remaining" className={clock.seconds <= 5 ? "mw-urgent" : undefined}>{clock.seconds}s</span>}
          </div>
          <TableFelt table={table} />
          {table.last_action_timed_out && <p role="status">The previous action timed out.</p>}
          {!table.result && table.layers.length > 1 && table.state.seats.some(seat => seat.status === "all_in") && (
            <div className="mw-pots" aria-label="Pot detail">
              {table.layers.map((layer, index) => <span key={index}>{layerName(layer, index)} <strong>{chips(layer.amount)}</strong></span>)}
            </div>
          )}
          {!table.result && (
            <div className="mw-actions" aria-label="Your actions">
              {table.legal.actions.some(sized) && (
                <label className="mw-amount">Total amount
                  <input inputMode="numeric" value={amount} onChange={event => setAmount(event.target.value)} />
                  <small>{chips(table.legal.min_target ?? 0)}–{chips(table.legal.max_target ?? 0)}</small>
                </label>
              )}
              {table.legal.actions.map(action => (
                <button type="button" key={action} className={action === "check" || action === "call" ? "primary" : "secondary"}
                  aria-keyshortcuts={ACTION_KEY[action]} disabled={pending || clock?.seconds === 0 || (sized(action) && target === undefined)}
                  onClick={() => play(action)}>
                  {ACTION_LABEL[action]}{action === "call" && ` ${chips(table.legal.call_price)}`} <kbd>{ACTION_KEY[action]}</kbd>
                </button>
              ))}
            </div>
          )}
          {table.result && (
            <section className="mw-result" aria-labelledby="mw-result-title">
              <h3 id="mw-result-title">{table.state.end === "showdown" ? "Showdown" : "Hand ended by fold"}</h3>
              <p role="status">Your result <strong>{table.result.net[0] > 0 ? "+" : ""}{chips(table.result.net[0])} chips</strong></p>
              <ul>
                {table.result.layers.map((award, index) => (
                  <li key={index}>{award.refund_to !== null ? "Refund" : layerName(award.layer, index)}
                    {" · "}{award.awards.map(([seat, value]) => `${seatName(seat)} ${chips(value)}`).join(" / ")}
                  </li>
                ))}
              </ul>
              <button className="primary" disabled={pending} onClick={() => void send("POST", "/next", { revision: table.revision })}>Next hand</button>
            </section>
          )}
        </>
      )}
    </section>
  );
}
