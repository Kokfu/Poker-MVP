import assert from "node:assert/strict";
import test from "node:test";
import { createServer } from "vite";

test("multiway routes, shortcuts and inclusive street targets", async (t) => {
  const vite = await createServer({ server: { middlewareMode: true, ws: false } });
  t.after(() => vite.close());
  const { shortcut, totalTarget } = await vite.ssrLoadModule("/src/MultiwayPractice.tsx");
  const { routeFromHash, hashForRoute } = await vite.ssrLoadModule("/src/App.tsx");
  assert.equal(routeFromHash(hashForRoute("multiway")), "multiway");
  const facing = ["fold", "call", "raise", "all_in"];
  for (const [key, action] of [["f", "fold"], ["C", "call"], ["b", "raise"], ["A", "all_in"]]) {
    assert.equal(shortcut(key, facing), action);
  }
  assert.equal(shortcut("c", ["check", "bet"]), "check");
  assert.equal(shortcut("b", ["check", "bet"]), "bet");
  assert.equal(shortcut("b", ["check"]), undefined);
  assert.equal(shortcut("Enter", facing), undefined);
  assert.equal(totalTarget("150", 150, 5000), 150);
  assert.equal(totalTarget("5000", 150, 5000), 5000);
  for (const invalid of ["", " 150", "150.1", "1e3", "149", "5001", "99999999999999999999"]) {
    assert.equal(totalTarget(invalid, 150, 5000), undefined);
  }
  assert.equal(totalTarget("150", null, null), undefined);
});
