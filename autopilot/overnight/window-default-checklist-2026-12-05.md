# Checklist: making a 120-hand window the Coach default

Written on 2026-12-04 while the registered gate (`autopilot/prereg-window-120.md`) ran.
**Nothing on this list has been changed.** Use it only if the gate PASSES and the owner then
chooses to make a 120-hand window the default. A FAIL leaves everything as it is.

## 1. The setting

- `backend/coach/service.py`, `advice_profile_window()` (line 209). Today an unset, `0` or
  invalid `POKER_COACH_PROFILE_WINDOW` means "all saved hands" (`None`). Change it so that:
  - unset → `120`;
  - a positive integer → that many hands;
  - the opt-out value (section 5) → `None` (all saved hands);
  - anything else → `120`, not "all hands", so a typo can't silently restore the old default.
- Add a comment next to the lock-weighting comment (line 338) naming the gate result file,
  as was done for capped locks.
- No solver change is needed: `SolverBot.profile_window` (`backend/solver/bot.py:236`) is
  already part of the solve-cache key (line 513), so cached solves for all-hands and
  windowed profiles never mix. Existing disk-cache entries stay valid for opted-out users.
- Semantics check before switching: the gate's window counts the opponent's last 120 hands
  **per seat orientation**, one profile per orientation. The Coach keeps one profile per
  opponent name, so "last 120 saved hands of that opponent" is the direct equivalent.
  Hands are ordered by save order (`profile_for(..., window=...)`), which matches the
  simulator's completed-hand order as long as the user logs hands in play order.

## 2. Reference spots to re-record

- Run `python -m coach.reference_spots` from `backend` (with `COACH_DB_PATH` on a scratch
  copy) after the change. Both fixture histories (`Reference tight`, `Reference aggressive`)
  hold 48 hands, fewer than 120, so a 120-hand window drops nothing and **all 192
  fingerprints are expected to stay the same**. If any differs, stop: that means the window
  path is not a no-op below 120 hands, and it needs investigating before `--record`.
- Because the fixture never exceeds 120 hands, the default window would not be exercised by
  the reference set at all. Add a third fixture history with more than 120 hands (for example
  240 hands whose style changes halfway, like `test_coach_profile_window_changes_style...`)
  and record its spots with `--record` in a separate, reviewed commit, so later changes to
  the windowed default are pinned.
- `backend/test_coach_reference_spots.py:11` deletes `POKER_COACH_PROFILE_WINDOW` so the
  default is tested. Keep that; after the change it tests the 120-hand default.

## 3. Tests that assume all-hands profiles

- `backend/test_coach_advice_cache.py:142`
  `test_coach_profile_window_changes_style_reads_and_separates_solves` treats the unset
  variable as "all hands": it expects `hands_observed` 240 for the unset case and 120 for
  `120`, and `advice(240) == full`. After the change the unset case is 120. Rewrite it to use
  the opt-out value for "all hands", and add a case asserting unset == 120.
- Same file, line 179: `display_profile_for(...) == {**display, "advice_window": 120}`
  assumes `display` (unset) has no `advice_window`. With a default of 120 the unset display
  will already include `advice_window: 120`; adjust.
- Same file, line 93 onward (lock-weighting test): stores exactly 120 hands, so a 120-hand
  window changes nothing there; no edit expected, but re-run it.
- `backend/coach/service.py:417`: `display_profile_for` adds `advice_window` only when a
  window is set. With a default it will always be present unless opted out; check every
  test that compares the whole profile payload (`grep -n "advice_window\|recent_play"
  backend/test_coach*.py`).
- `frontend/src/Coach.tsx:1034`: shows "Advice uses all saved hands." when
  `advice_window` is undefined, else "Advice uses the last N saved hands." No code change is
  needed, but the Node test and the `coach-ui-test` browser check should confirm the new
  default text appears.
- Run the full CI set afterwards: `pytest -m "not machine_exact"`, `pytest -m machine_exact`
  (192 spots), `npx.cmd tsc -b`, `node --test test/*.test.mjs`, `npm.cmd run build`.

## 4. README text

In "How opponent learning works":

- Replace "By default, advice uses all saved hands." with "By default, advice uses each
  opponent's last 120 saved hands." and say the profile panel still shows the last 50 hands
  and all-time rates.
- Replace the paragraph "For local testing, set `POKER_COACH_PROFILE_WINDOW`..." with the
  new default, how to pick another number, and the opt-out (section 5).
- Add the gate's registered result in one plain paragraph with the pooled estimate and its
  interval, and link `autopilot/overnight/window-gate-result-2026-12-05.md`, as was done for
  capped locks.

## 5. The opt-out

- `POKER_COACH_PROFILE_WINDOW=all` (also accept `0`, today's meaning) before starting the
  API restores advice from all saved hands. Document it in the README next to
  `POKER_COACH_LOCK_WEIGHTING=confidence`.
- Keep the opt-out tested: one test that `all` and `0` give `None` and that the display
  then reads "Advice uses all saved hands."

## Not on this list

- Night 7's `fresh_capped` (reset every session) has no Coach equivalent and is not part of
  this change.
- Capped lock weights stay as they are; the window and the weights are independent settings.
