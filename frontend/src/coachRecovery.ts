import type { RawSpot } from "./Coach";
import { access, coachFetch } from "./device";

export const PREFIX = "coach.manual.v1.";
export const PREFS = "coach.prefs.v1";
export const normalize = (name: string) => name.trim().replace(/\s+/g, " ");
export const stale = (time: number) => Date.now() - time > 7 * 86400000 || time > Date.now() + 60000;
export const randomId = () => Array.from(crypto.getRandomValues(new Uint8Array(16)),
  byte => byte.toString(16).padStart(2, "0")).join("");

export type Draft = {
  version: 1;
  target: string;
  time: number;
  opponent: string;
  spot: RawSpot;
  started: boolean;
  boardDraft: string[];
  shown: string[];
  undo: [number, number][];
  amount: string;
  typed: boolean;
  exploit: boolean;
  autoSave: boolean;
  autoContinue: boolean;
  carryStacks: boolean;
  pending?: string;
};

function cards(value: unknown, limit: number): value is string[] {
  return Array.isArray(value) && value.length <= limit &&
    value.every(c => typeof c === "string" && /^[2-9TJQKA][cdhs]$/.test(c));
}

// Never restore advice, server responses, practice seats or a user-supplied URL.
export function decode(raw: string, target: string, id: string): Draft | undefined {
  try {
    if (raw.length > 65536 || !/^[a-f0-9]{32}$/.test(id)) return;
    const d: Draft = JSON.parse(raw);
    const s = d.spot;
    if (!Object.keys(s).every(key => ["hero_cards", "board", "hero_position", "small_blind", "big_blind",
      "hero_stack", "villain_stack", "actions", "villain_cards"].includes(key))) return;
    if (d.version !== 1 || d.target !== target || !Number.isSafeInteger(d.time) || d.time < 0 ||
        typeof d.opponent !== "string" || d.opponent.length > 60 || (target === "guest" && d.opponent) ||
        typeof d.amount !== "string" || d.amount.length > 32 ||
        ![d.started, d.typed, d.exploit, d.autoSave, d.autoContinue, d.carryStacks].every(b => typeof b === "boolean") ||
        !["button", "big_blind"].includes(s.hero_position) ||
        ![s.small_blind, s.big_blind, s.hero_stack, s.villain_stack].every(n => Number.isSafeInteger(n) && n > 0) ||
        !cards(s.hero_cards, 2) || !s.hero_cards.length || (d.started && s.hero_cards.length !== 2) ||
        !cards(s.board, 5) || ![0, 3, 4, 5].includes(s.board.length) ||
        !cards(d.boardDraft, 3) || !cards(d.shown, 2) ||
        JSON.stringify(s.villain_cards) !== JSON.stringify(d.shown.length === 2 ? d.shown : null)) return;
    const all = [...s.hero_cards, ...s.board, ...d.boardDraft, ...d.shown];
    if (new Set(all).size !== all.length || !Array.isArray(s.actions) || s.actions.length > 80 ||
        s.actions.some(a => !Object.keys(a).every(key => ["actor", "action", "amount"].includes(key)) ||
          !["hero", "villain"].includes(a.actor) ||
          !["fold", "check", "call", "bet", "raise", "all_in"].includes(a.action) ||
          (a.amount != null && (!Number.isSafeInteger(a.amount) || a.amount <= 0))) ||
        !Array.isArray(d.undo) || d.undo.length > 84 || d.undo.some(pair => !Array.isArray(pair) ||
          pair.length !== 2 || !Number.isInteger(pair[0]) || pair[0] < 0 || pair[0] > s.actions.length ||
          ![0, 3, 4, 5].includes(pair[1]) || pair[1] > s.board.length)) return;
    if (!d.started && (s.actions.length || s.board.length || d.shown.length || d.boardDraft.length || d.undo.length)) return;
    if (d.pending !== undefined && (!d.started || !d.opponent.trim() ||
        d.pending !== JSON.stringify({ ...s, opponent: d.opponent.trim(), save_id: id }))) return;
    return d;
  } catch { return; }
}

export class Slot {
  readonly key: string;
  constructor(target: string, readonly id = randomId(), private last: string | null = null) {
    this.key = PREFIX + target + "." + id;
  }

  change(next?: Draft) {
    try {
      if (localStorage.getItem(this.key) !== this.last) return "changed";
      const raw = next ? JSON.stringify(next) : null;
      if (raw === null) localStorage.removeItem(this.key);
      else localStorage.setItem(this.key, raw);
      this.last = raw;
      return "ok";
    } catch { return "unavailable"; }
  }
}

export function recover(target: string) {
  const items: { slot: Slot; draft?: Draft }[] = [];
  const prefix = PREFIX + target + ".";
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      if (!key?.startsWith(prefix)) continue;
      const id = key.slice(prefix.length);
      const raw = localStorage.getItem(key);
      if (raw !== null) items.push({ slot: new Slot(target, id, raw), draft: decode(raw, target, id) });
    }
    items.sort((a, b) => (b.draft?.time ?? 0) - (a.draft?.time ?? 0));
    return { items, error: false };
  } catch { return { items, error: true }; }
}

/** Drafts in this browser for any other database, or from when this device was paired. */
export function strays(target: string) {
  const targets = new Set<string>();
  try {
    for (let i = 0; i < localStorage.length; i++) {
      const key = localStorage.key(i);
      const other = key?.startsWith(PREFIX) ? key.slice(PREFIX.length).split(".")[0] : undefined;
      if (other && other !== target) targets.add(other);
    }
  } catch { return []; }
  return [...targets].flatMap(other => recover(other).items);
}

/** Hands typed as a guest have no opponent and no pending save, so a paired device can carry them on. */
export function adoptGuestDrafts(target: string) {
  for (const { slot, draft } of recover("guest").items) {
    if (draft && new Slot(target, slot.id).change({ ...draft, target }) === "ok") slot.change();
  }
}

export function eraseRetry(target: string, id: string) {
  const { items, error } = recover(target);
  const item = items.find(entry => entry.slot.id === id);
  return !error && (!item || item.slot.change() === "ok");
}

export type SavedHand = { id: number; created_at: string; save_id?: string; spot: RawSpot };

export async function eraseHand(target: string, name: string, record: SavedHand) {
  const when = new Date(record.created_at).toLocaleString();
  if (!window.confirm(`Permanently delete hand #${record.id} vs ${name} (${record.spot.hero_cards.join(" ")}, ${when})? This removes its browser retry and ALL previous managed backups. Coach will try to back up the hands that remain.`)) return false;
  if (await access() !== target) throw new Error("Database changed. Reload to check history.");
  const response = await coachFetch(`/api/coach/hands/${record.id}`, { method: "DELETE", redirect: "error" });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(typeof body.detail === "string" ? body.detail : "Could not delete this hand");
  }
  if (record.save_id && !eraseRetry(target, record.save_id)) alert("Hand erased. Check local drafts before retrying any saved hands.");
  return true;
}

// Explicit erase applies only to this server's manual drafts and name preference.
export function eraseLocal(target: string, name?: string) {
  const { items, error } = recover(target);
  let failed = error;
  for (const { slot, draft } of items) {
    if (name && !draft) { failed = true; continue; }
    if (name && draft && normalize(draft.opponent) !== normalize(name)) continue;
    if (slot.change() !== "ok") failed = true;
  }
  try {
    if (!name) localStorage.removeItem(PREFS);
    else {
      const prefs = JSON.parse(localStorage.getItem(PREFS) ?? "{}");
      if (normalize(prefs.opponent ?? "") === normalize(name)) localStorage.removeItem(PREFS);
    }
  } catch { failed = true; }
  return !failed;
}
