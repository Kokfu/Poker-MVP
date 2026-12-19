import assert from "node:assert/strict";
import test from "node:test";
import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { createServer } from "vite";

test("multiway Coach intro and optional opponent actions", async (t) => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { default: CoachMultiway, multiwayIntro } = await vite.ssrLoadModule("/src/CoachMultiway.tsx");

  await t.test("the intro says what each setting assumes", () => {
    const both = multiwayIntro(4, { opponentActions: true, implicitRange: true });
    assert.match(both, /Before the flop it assumes random hands\. From the flop on it gives more weight to hands that could have called preflop\./);
    assert.match(both, /If you like, open Opponent actions/);
    assert.doesNotMatch(both, /against 4 random hands/);

    const neither = multiwayIntro(4, { opponentActions: false, implicitRange: false });
    assert.match(neither, /against 4 random hands/);
    assert.doesNotMatch(neither, /called preflop|Opponent actions/);

    assert.doesNotMatch(multiwayIntro(3, { opponentActions: true, implicitRange: false }), /called preflop/);
    assert.doesNotMatch(multiwayIntro(3, { opponentActions: false, implicitRange: true }), /Opponent actions/);
  });

  await t.test("the opponent actions panel starts collapsed and is hidden when the setting is off", () => {
    const on = renderToStaticMarkup(createElement(CoachMultiway, { opponents: 3, settings: { opponent_actions: true, implicit_range: true } }));
    const panel = on.match(/<details[^>]*>/);
    assert.ok(panel, "the panel is a details element");
    assert.doesNotMatch(panel[0], /\sopen/);
    assert.match(on, /<summary>Opponent actions \(optional\)<\/summary>/);

    const off = renderToStaticMarkup(createElement(CoachMultiway, { opponents: 3, settings: { opponent_actions: false } }));
    assert.doesNotMatch(off, /<details|Opponent actions/);
  });
});
