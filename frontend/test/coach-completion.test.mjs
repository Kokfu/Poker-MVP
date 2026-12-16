import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "vite";

test("Coach hand completion", async (t) => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { createHandSave, carriedStacks, requestCoachAdvice } = await vite.ssrLoadModule("/src/Coach.tsx");

  await t.test("unconfirmed saves retry one immutable request, separate hands get new IDs", async (scenario) => {
    const spot = { hero_cards: ["As", "Kd"], actions: [{ actor: "hero", action: "fold" }], villain_cards: null };
    const sent = [];
    scenario.mock.method(globalThis, "fetch", async (url, request) => {
      assert.equal(url, "/api/coach/hands");
      sent.push(request.body);
      if (sent.length === 1) throw new Error("response lost");
      if (sent.length === 2) return new Response("{");
      if (sent.length === 3) return Response.json({ logged: false, opponent_profile: { hands_observed: 1 } });
      return Response.json({ logged: true, opponent_profile: { hands_observed: 1 } });
    });
    const save = createHandSave(spot, "A/B");
    await assert.rejects(save(), /response lost/);
    await assert.rejects(save(), /did not confirm/);
    await assert.rejects(save(), /did not confirm/);
    assert.equal((await save()).hands_observed, 1);
    assert.equal(new Set(sent).size, 1);
    await createHandSave(spot, "A/B")();
    const first = JSON.parse(sent[0]);
    const next = JSON.parse(sent.at(-1));
    assert.match(first.save_id, /^[0-9a-f]{32}$/);
    assert.notEqual(first.save_id, next.save_id);
    assert.deepEqual(first, { ...spot, opponent: "A/B", save_id: first.save_id });
  });

  await t.test("a superseded showdown cannot supply the result after a card edit", async (scenario) => {
    const controller = new AbortController();
    let finish;
    scenario.mock.method(globalThis, "fetch", () => new Promise(resolve => { finish = resolve; }));
    const stale = requestCoachAdvice({ signal: controller.signal });
    controller.abort();
    finish(Response.json({ status: "hand_complete", summary: { showdown: true, hero_net: -250 } }));
    await assert.rejects(stale, { name: "AbortError" });
  });

  await t.test("stack carryover uses the current net and conserves chips", () => {
    const stacks = { hero: "10000", villain: "10000" };
    assert.deepEqual(carriedStacks(stacks, -250), { hero: "9750", villain: "10250" });
    assert.deepEqual(carriedStacks(stacks, 250), { hero: "10250", villain: "9750" });
    assert.deepEqual(carriedStacks(stacks, 0), stacks);
    assert.deepEqual(carriedStacks(stacks, undefined), stacks);
  });
});
