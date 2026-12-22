import assert from "node:assert/strict";
import { readdirSync, readFileSync } from "node:fs";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("paired device browser behaviour", async t => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { access, coachFetch, deviceToken, guessName, pairDevice, whoami, UNPAIRED } = await vite.ssrLoadModule("/src/device.ts");
  const { Slot, adoptGuestDrafts, recover, strays } = await vite.ssrLoadModule("/src/coachRecovery.ts");
  const { createHandSave } = await vite.ssrLoadModule("/src/Coach.tsx");
  const { KeptHands, PairThisDevice } = await vite.ssrLoadModule("/src/Pairing.tsx");
  const db = new Map();
  let full = false;
  const storage = {
    get length() { return db.size; },
    key(i) { return [...db.keys()][i]; },
    getItem(key) { return db.get(key) ?? null; },
    setItem(key, value) { if (full) throw new Error("quota"); db.set(key, value); },
    removeItem(key) { db.delete(key); },
  };
  Object.defineProperty(globalThis, "localStorage", { configurable: true, value: storage });
  const target = "a".repeat(64);
  const token = "T".repeat(43);
  const events = [];
  const realDispatch = globalThis.dispatchEvent;
  globalThis.dispatchEvent = event => { events.push(event.type); return true; };
  t.after(() => { delete globalThis.localStorage; globalThis.dispatchEvent = realDispatch; });
  t.beforeEach(() => { db.clear(); events.length = 0; full = false; });
  const spot = { hero_cards: ["As", "Kd"], board: [], hero_position: "button",
    small_blind: 50, big_blind: 100, hero_stack: 10000, villain_stack: 10000,
    actions: [{ actor: "hero", action: "fold", amount: null }], villain_cards: null };
  const draft = { version: 1, target, time: Date.now(), opponent: "Ann", spot, started: true,
    boardDraft: [], shown: [], undo: [[0, 0]], amount: "", typed: false, exploit: false,
    autoSave: true, autoContinue: true, carryStacks: true };

  await t.test("pairing keeps the token and later requests carry it in a header only", async scenario => {
    const sent = [];
    scenario.mock.method(globalThis, "fetch", async (url, init) => {
      sent.push({ url, init });
      return url === "/api/coach/pair" ? Response.json({ token, name: "Phone" }, { status: 201 })
        : Response.json({ level: "paired", target, device: "Phone" });
    });
    await pairDevice("123 456", "Phone");
    assert.deepEqual(JSON.parse(sent[0].init.body), { code: "123 456", name: "Phone" });
    assert.equal(deviceToken(), token);
    assert.deepEqual(await whoami(), { level: "paired", target, device: "Phone" });
    await coachFetch("/api/practice/table", { headers: new Headers({ Authorization: "Bearer key" }) });
    assert.equal(sent[2].init.headers.get("X-Coach-Device"), token);
    assert.equal(sent[2].init.headers.get("Authorization"), "Bearer key");
    assert.ok(sent.every(({ url }) => !url.includes(token)));
    await coachFetch("https://elsewhere.invalid/api/");
    assert.equal(sent[3].init, undefined);
  });

  await t.test("a code is not spent when the browser cannot keep the pairing", async scenario => {
    const fetched = scenario.mock.method(globalThis, "fetch", async () => Response.json({ token }));
    full = true;
    await assert.rejects(pairDevice("123456", "Phone"), /cannot remember/);
    assert.equal(fetched.mock.callCount(), 0);
    full = false;
    fetched.mock.mockImplementation(async () => Response.json({ detail: "That code is not right." }, { status: 403 }));
    await assert.rejects(pairDevice("123456", "Phone"), /not right/);
    assert.equal(deviceToken(), "");
  });

  await t.test("a save refused after removal keeps the exact request for the next pairing", async scenario => {
    db.set("coach.device.v1", token);
    let level = "guest";
    const posts = [];
    scenario.mock.method(globalThis, "fetch", async (url, init) => {
      if (url === "/api/coach/access") return Response.json(level === "guest" ? { level } : { level, target });
      posts.push(init.body);
      return Response.json({ logged: true, opponent_profile: { hands_observed: 1 } });
    });
    const slot = new Slot(target);
    const save = createHandSave(spot, "Ann", slot.id, target);
    slot.change({ ...draft, pending: save.payload });
    await assert.rejects(save(), /no longer paired/);
    assert.ok(events.includes(UNPAIRED));
    assert.equal(posts.length, 0);
    // As a guest the hand is listed, not resumable and not lost.
    assert.equal(await access(), "guest");
    assert.equal(recover("guest").items.length, 0);
    const [kept] = strays("guest");
    assert.equal(kept.draft.opponent, "Ann");
    const page = renderToStaticMarkup(createElement(KeptHands, { target: "guest" }));
    assert.match(page, /1 hand kept on this device/);
    assert.match(page, /As Kd/);
    assert.match(page, /Save unconfirmed/);
    // Pairing again with the same database brings it back with the same save ID.
    level = "paired";
    assert.equal(await access(), target);
    assert.equal(strays(target).length, 0);
    const [{ draft: found, slot: same }] = recover(target).items;
    await createHandSave(found.spot, found.opponent, same.id, target, found.pending)();
    assert.deepEqual(posts, [save.payload]);
  });

  await t.test("a 403 for a paired device reports the removal, a guest's does not", async scenario => {
    scenario.mock.method(globalThis, "fetch", async () => Response.json({ detail: "no" }, { status: 403 }));
    await coachFetch("/api/coach/opponents");
    assert.deepEqual(events, []);
    db.set("coach.device.v1", token);
    await coachFetch("/api/coach/opponents");
    assert.deepEqual(events, [UNPAIRED]);
  });

  await t.test("a guest hand carries over to pairing, and other databases stay separate but visible", () => {
    new Slot("guest").change({ ...draft, target: "guest", opponent: "" });
    new Slot("b".repeat(64)).change({ ...draft, target: "b".repeat(64), opponent: "Old" });
    adoptGuestDrafts(target);
    assert.equal(recover("guest").items.length, 0);
    const [item] = recover(target).items;
    assert.equal(item.draft.target, target);
    assert.deepEqual(strays(target).map(entry => entry.draft.opponent), ["Old"]);
    assert.match(renderToStaticMarkup(createElement(KeptHands, { target })), /another Coach database/);
  });

  await t.test("the guest page offers pairing and says when a device was removed", () => {
    assert.match(renderToStaticMarkup(createElement(PairThisDevice)), /<summary>Pair this device<\/summary>/);
    db.set("coach.device.v1", token);
    assert.match(renderToStaticMarkup(createElement(PairThisDevice)), /no longer paired/);
    assert.equal(guessName("Mozilla/5.0 (Linux; Android 13; CPH2375)"), "Android phone");
  });

  await t.test("every Coach, Drills and practice request goes through coachFetch", () => {
    const root = new URL("../src/", import.meta.url);
    for (const file of readdirSync(root, { recursive: true }).map(String)) {
      if (!/\.tsx?$/.test(file) || file === "device.ts") continue;
      const source = readFileSync(new URL(file.replaceAll("\\", "/"), root), "utf8");
      assert.doesNotMatch(source, /(?<![\w.])fetch\(\s*[`"']\/api\/(?:coach|drills|practice)/, file);
      if (/API\s*=\s*"\/api\/practice/.test(source)) assert.doesNotMatch(source, /(?<![\w.])fetch\(/, file);
    }
  });
});
