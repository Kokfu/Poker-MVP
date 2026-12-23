import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "vite";

test("manual Coach browser recovery", async t => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { createHandSave } = await vite.ssrLoadModule("/src/Coach.tsx");
  const { Slot, recover, eraseLocal, eraseRetry, stale, PREFS } = await vite.ssrLoadModule("/src/coachRecovery.ts");
  const db = new Map();
  const storage = {
    get length() { return db.size; },
    key(i) { return [...db.keys()][i]; },
    getItem(key) { return db.get(key) ?? null; },
    setItem(key, value) { db.set(key, value); },
    removeItem(key) { db.delete(key); },
  };
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: storage });
  t.after(() => { delete globalThis.localStorage; });
  const target = "a".repeat(64);
  const spot = { hero_cards: ["As", "Kd"], board: [], hero_position: "button",
    small_blind: 50, big_blind: 100, hero_stack: 10000, villain_stack: 10000,
    actions: [{ actor: "hero", action: "fold", amount: null }], villain_cards: null };
  const draft = { version: 1, target, time: Date.now(), opponent: "A/B", spot, started: true,
    boardDraft: [], shown: [], undo: [[0, 0]], amount: "", typed: false, exploit: false,
    autoSave: true, autoContinue: true, carryStacks: true };

  await t.test("a lost response survives restart and retries exactly, even with an identical next hand", async scenario => {
    const sent = [];
    let server = target;
    scenario.mock.method(globalThis, "fetch", async (url, request) => {
      if (url === "/api/coach/access") return Response.json({ level: "host", target: server });
      assert.equal(request.headers["X-Coach-Target"], target);
      sent.push(request.body);
      if (sent.length === 1) throw new Error("lost");
      return Response.json({ logged: true, opponent_profile: { hands_observed: 1 } });
    });
    const before = new Slot(target);
    const first = createHandSave(spot, draft.opponent, before.id, target);
    before.change({ ...draft, pending: first.payload });
    await assert.rejects(first(), /lost/);
    const [{ slot, draft: recovered }] = recover(target).items;
    assert.equal(recover("other").items.length, 0);
    const retry = createHandSave(recovered.spot, recovered.opponent, slot.id, target, recovered.pending);
    server = "b".repeat(64);
    await assert.rejects(retry(), /original/);
    assert.equal(sent.length, 1);
    server = target;
    await retry();
    slot.change();
    assert.equal(sent[0], sent[1]);
    assert.equal(recover(target).items.length, 0);
    await createHandSave(spot, draft.opponent, new Slot(target).id, target)();
    assert.notEqual(sent[2], sent[0]);
  });

  await t.test("changed, corrupt and mismatched drafts cannot be submitted", () => {
    const slot = new Slot(target);
    slot.change(draft);
    const other = recover(target).items[0].slot;
    slot.change({ ...draft, opponent: "Other" });
    assert.equal(other.change(), "changed");
    const pending = createHandSave(spot, draft.opponent, slot.id, target).payload;
    for (const value of ["{", "null", JSON.stringify({ ...draft, version: 2 }),
        JSON.stringify({ ...draft, opponent: "Other", pending }),
        JSON.stringify({ ...draft, pending, target: "different" }),
        JSON.stringify({ ...draft, spot: { ...spot, hero_cards: ["As", "As"] } })]) {
      db.set(slot.key, value);
      assert.equal(recover(target).items[0].draft, undefined);
    }
    assert.equal(stale(Date.now() - 8 * 86400000), true);
    assert.equal(stale(Date.now()), false);
    assert.equal(recover(target).items[0].slot.change(), "ok");
  });

  await t.test("erase is scoped to the database and opponent", () => {
    new Slot(target).change(draft);
    const identical = new Slot(target);
    identical.change(draft);
    assert.ok(eraseRetry(target, identical.id));
    assert.equal(recover(target).items.length, 1);
    new Slot(target).change({ ...draft, opponent: "Other" });
    new Slot("other").change({ ...draft, target: "other" });
    db.set(PREFS, JSON.stringify({ opponent: draft.opponent }));
    db.set("unrelated", "keep");
    assert.ok(eraseLocal(target, draft.opponent));
    assert.equal(db.has(PREFS), false);
    assert.equal(recover(target).items[0].draft.opponent, "Other");
    assert.ok(eraseLocal(target));
    assert.equal(recover(target).items.length, 0);
    assert.equal(recover("other").items.length, 1);
    assert.equal(db.get("unrelated"), "keep");
  });

  await t.test("unavailable and full storage are reported without crashing", scenario => {
    scenario.mock.method(storage, "setItem", () => { throw new Error("quota"); });
    assert.equal(new Slot(target).change(draft), "unavailable");
    scenario.mock.method(storage, "key", () => { throw new Error("blocked"); });
    assert.ok(recover(target).error);
    assert.equal(eraseLocal(target), false);
  });
});
