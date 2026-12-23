import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("GTO-style advice next to adjusted advice", async (t) => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { BaselinePlay, MixComparison, comparePlays, mixRows, pickNote, requestBaseline } = await vite.ssrLoadModule("/src/AdviceComparison.tsx");
  const spot = { hero_cards: ["As", "Kd"], board: [], hero_position: "button", small_blind: 50, big_blind: 100,
    hero_stack: 10000, villain_stack: 10000, actions: [] };
  const adjusted = { action: "raise", amount: 900 };
  const adjustedMix = [{ label: "fold", frequency: 0.1 }, { label: "raise_900", frequency: 0.9 }];
  const ready = { status: "ready", advice: { action: "call", amount: null }, chosen: "call",
    options: [{ label: "fold", frequency: 0.125 }, { label: "call", frequency: 0.5 }, { label: "raise_900", frequency: 0.375 }] };
  const answer = { status: "hero_to_act", advice: ready.advice, explanation: { source: "postflop_solve" }, explain: { chosen: "call", options: ready.options } };
  const speculative = (init) => init.headers["X-Coach-Speculative"] === "1";

  await t.test("asks for the same spot without the opponent, stoppable solve first", async (scenario) => {
    const sent = [];
    scenario.mock.method(globalThis, "fetch", async (url, init) => {
      assert.equal(url, "/api/coach/advise");
      sent.push(init);
      return speculative(init) ? new Response(null, { status: 204 }) : Response.json(answer);
    });
    assert.deepEqual(await requestBaseline(spot, new AbortController().signal), ready);
    assert.deepEqual(sent.map(speculative), [true, false]);
    assert.equal(sent[0].body, sent[1].body);
    assert.deepEqual(JSON.parse(sent[0].body), { ...spot, villain_cards: null, opponent: null, exploit: false });
  });

  await t.test("leaving the spot during the solve sends nothing more", async (scenario) => {
    const controller = new AbortController();
    const sent = [];
    scenario.mock.method(globalThis, "fetch", (url, init) => {
      sent.push(init);
      return new Promise((resolve, reject) => init.signal.addEventListener("abort", () => reject(init.signal.reason)));
    });
    const request = requestBaseline(spot, controller.signal);
    controller.abort();
    await assert.rejects(request, { name: "AbortError" });
    assert.equal(sent.length, 1);
  });

  await t.test("a late answer for an old spot is dropped", async (scenario) => {
    const controller = new AbortController();
    let finish;
    scenario.mock.method(globalThis, "fetch", (url, init) => speculative(init)
      ? Promise.resolve(new Response(null, { status: 204 })) : new Promise((resolve) => { finish = resolve; }));
    const request = requestBaseline(spot, controller.signal);
    await new Promise(setImmediate);
    controller.abort();
    finish(Response.json(answer));
    await assert.rejects(request, { name: "AbortError" });
  });

  await t.test("server errors fail, and rule-based fallback advice is not called GTO-style", async (scenario) => {
    let response = () => Response.json({ detail: "bad" }, { status: 500 });
    scenario.mock.method(globalThis, "fetch", async () => response());
    await assert.rejects(requestBaseline(spot, new AbortController().signal), /Could not load/);
    response = () => Response.json({ ...answer, explanation: { source: "fallback" } });
    assert.deepEqual(await requestBaseline(spot, new AbortController().signal), { status: "unavailable" });
  });

  await t.test("compares action and amount", () => {
    assert.equal(comparePlays(adjusted, adjusted), "same play");
    assert.equal(comparePlays({ action: "raise", amount: 600 }, adjusted), "same action, different amount");
    assert.equal(comparePlays({ action: "call", amount: null }, adjusted), "different action");
  });

  await t.test("a rare pick is shown with its share and the more common play", () => {
    const mix = [{ label: "fold", frequency: 0.72 }, { label: "call", frequency: 0.27 }, { label: "raise_1100", frequency: 0.01 }];
    assert.equal(pickNote(mix, "call"), " (27%), more often Fold (72%)");
    assert.equal(pickNote(mix, "fold"), " (72%)");
    assert.equal(pickNote([{ label: "fold", frequency: 0.5 }, { label: "call", frequency: 0.5 }], "call"), " (50%)");
    assert.equal(pickNote([], null), "");
  });

  await t.test("the mix covers options from both sides and the changes match the shown percentages", () => {
    assert.deepEqual(mixRows(ready.options, adjustedMix), [
      { label: "fold", before: 13, after: 10, change: -3 },
      { label: "raise_900", before: 38, after: 90, change: 52 },
      { label: "call", before: 50, after: 0, change: -50 },
    ]);
  });

  await t.test("shows both plays without claiming perfect GTO", () => {
    const play = (baseline) => renderToStaticMarkup(createElement(BaselinePlay, { baseline, adjusted, busy: false, onRetry() {} }));
    const mix = (baseline) => renderToStaticMarkup(createElement(MixComparison, { baseline, adjusted: adjustedMix }));
    assert.match(play(ready), /GTO-style \(no reads\): <strong>Call<\/strong> \(50%\) · different action/);
    assert.match(mix(ready), /Raise to 900<\/th><td>38%<\/td><td><strong>90%<\/strong><\/td><td>\+52</);
    assert.match(mix(ready), /approximation/);
    assert.doesNotMatch(play(ready) + mix(ready), /perfect|optimal/i);
    // While loading, the adjusted column is already there, so the rows do not move later.
    assert.match(play({ status: "loading" }), /working it out/);
    assert.match(mix({ status: "loading" }), /<strong>90%<\/strong>/);
    assert.match(play({ status: "failed" }), /could not be loaded.*<button type="button".*Try again/);
    assert.equal(mix({ status: "failed" }), "");
    assert.match(play({ status: "unavailable" }), /not available for this spot/);
    assert.doesNotMatch(play({ status: "unavailable" }), /button/);
  });
});
