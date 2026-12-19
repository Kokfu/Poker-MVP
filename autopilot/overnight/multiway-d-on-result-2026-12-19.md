# Multiway version D on by default: result (December 19, 2026)

The owner decided to turn on multiway "version D" in the Coach. D means both
settings are on:

- `POKER_COACH_MULTIWAY_IMPLICIT`: after the flop, the estimate gives more
  weight to hands that could have called preflop ("likely hands");
- `POKER_COACH_MULTIWAY_RANGES`: you can enter what each opponent did, and
  those actions narrow that opponent's range ("opponent actions").

This branch turns D on by default for **2 to 7 opponents**. With
**8 opponents** it keeps the old default (both off), because D failed its
registered timing test there. Nothing is committed.

## What changed

**Settings** (`backend/coach/multiway.py`, `backend/main.py`)

- Both settings are on unless set to `0`. Each `=0` turns off only its own
  part. B (actions only) and C (likely hands only) are not on by default; you
  get them only by setting the other one to `0`.
- With 8 opponents both stay off unless set to exactly `1`, as before
  December 19. This is in code (`DEFAULT_ON_MAX_OPPONENTS = 7`), with a comment
  pointing at this file.
- `GET /api/coach/multiway/settings` takes an optional `?opponents=N`. Without
  it, the answer is for 2 to 7 opponents, as before. The page asks with the
  opponent count it shows.
- An entered action with 8 opponents is refused (422) unless the setting is
  `1`, exactly as every count was before.

**Advice notes** (`_note()` in `backend/coach/multiway.py`). Each note now
says only what the estimate really did for that request:

| Situation | Note says |
| --- | --- |
| no ranges used (preflop with nothing entered, 1 opponent, 8 opponents, or the likely-hands setting off with nothing entered) | random hands and pot odds only (unchanged text) |
| entered actions, no likely hands (preflop, 1 opponent, or setting off) | entered actions narrow each acting opponent's range; if some opponents have none, "Opponents without recorded actions are treated as holding random hands" |
| after the flop, likely hands, nothing entered | more weight to hands that could have called preflop |
| after the flop, likely hands, actions for every opponent | as above, and "Recorded actions further narrow each opponent's range" |
| after the flop, likely hands, actions for some opponents | as above, but "For opponents with recorded actions, those actions further narrow the range" |

The old notes said "each opponent's range" when only some opponents had
actions, and "starts from hands that could have called preflop", which
sounded like a hard cut. The likely-hands range is a soft weighting, so the
new text says "gives more weight to".

**Intro sentence** (`multiwayIntro()` in `frontend/src/CoachMultiway.tsx`).
It now depends on both settings. With D on it says the Coach assumes random
hands before the flop and gives more weight to hands that could have called
preflop from the flop on, and that you can open Opponent actions if you like.
With 8 opponents (or both off) it keeps the old random-hands sentence.
"Opponent tracking ... heads-up only" became "Saved opponent profiles ...
heads-up only", so it no longer seems to contradict the Opponent actions
panel.

**The "Opponent actions" panel.** It is now a closed `<details>` section
titled "Opponent actions (optional)". The title shows how many actions are
entered ("· 1 entered"), so entries are not hidden when it is closed. Entered
actions are still used when it is closed. Its heading is 41 px tall on a phone,
so it is easy to tap. Pressing Enter on the focused heading opens it instead
of asking for advice.

**Docs.** The README Coach summary, the multiway paragraphs, the API list and
the Limitations line are rewritten in plain words. ROADMAP and ARCHITECTURE
each got one sentence, because they said the settings were off by default.

**Tests.**

- `backend/test_coach_multiway_defaults.py` (new): defaults on; each `=0`;
  `0` with spaces; the API with defaults and with each part off; the
  8-opponent rule, including `=1` still turning it on; and the note in ten
  situations. In each one the test checks that every claim in the note
  matches which opponents actually got a range.
- `test_coach_multiway.py` and `test_coach_multiway_implicit.py`: three tests
  that assumed the settings were off now set what they need. One note check
  follows the new partly-entered wording. The saved-hash compatibility test is
  unchanged and still passes.
- `frontend/test/coach-multiway.test.mjs` (new): the intro for each setting
  combination; the panel renders closed and is absent when the setting is off.

## 7 and 8 opponents: timing against the limit

The rule was registered before timing in
[prereg-multiway-latency-7-8-2026-12-19.md](../prereg-multiway-latency-7-8-2026-12-19.md)
(written 18:03; the runner started 18:03:49). It is the same flat limit as the
morning re-test: a pooled p95 of at most 1,500 ms on typical hands, judged
separately for 7 and 8 opponents. The method and cohorts were also the same:
arms A and D only, four passes, quiet checks and speed checks. The code was a
`git archive` of `2ddd4fe`, not this branch.

**Verdict for D:**

| Opponents | Pooled p95 (typical) | Verdict |
| ---: | ---: | --- |
| 7 | 1,394 ms | **borderline pass**: pooled under 1,500, but pass 3 alone was 1,545 |
| 8 | 1,924 ms | **fail** |

Both carry the label **somewhat slow**: the speed check after the multiway job
had a median of 2,097 ms (1.39x night 12), over the 1,881 ms normal limit. The
speed check before was normal (948 ms, 0.63x). A labelled result is weaker
evidence, but it is reported as it is, with no second tries.

Typical hands, median / p95 in ms, 32 requests per pass, 128 pooled:

| Arm | Opponents | Pass 1 | Pass 2 | Pass 3 | Pass 4 | **Pooled** |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 7 | 272 / 311 | 259 / 298 | 265 / 298 | 428 / 507 | **271 / 492** |
| A | 8 | 300 / 342 | 294 / 325 | 296 / 329 | 502 / 576 | **300 / 547** |
| D | 7 | 713 / 895 | 673 / 762 | 1,301 / 1,545 | 1,086 / 1,274 | **843 / 1,394** |
| D | 8 | 1,048 / 1,203 | 1,035 / 1,230 | 1,784 / 1,960 | 1,734 / 1,960 | **1,299 / 1,924** |

For information only (the morning verdicts stand), the same run re-timed 2 to
6 opponents. D's pooled p95 was 433 / 519 / 606 / 702 / 998 ms. With
6 opponents, pass 1 was 1,564 ms. That pass was disturbed at the start: one
request took 2,030 ms.

**The PC slowed down partway through.** From about 18:24 (pass 3, arm D) other
programs were busier. Total CPU averaged 29% against 23% before (one test
process is about 8%), the clock fell from about 180% to 169% of base, and free
memory dipped to 760 MB. The default arm A shows the same thing: in pass 4 it
was 1.6 to 1.7 times slower than in passes 1 to 3. In passes 1 and 2, before
the slowdown, D's 8-opponent p95 was 1,203 and 1,230 ms, under the limit. That
does not change the registered verdict. It means 8 opponents might pass on a
quiet evening, and a new registered test would be needed to show it.

**Long (32-action) hands, report only.** 16 per pass, 64 per arm and count,
less those refused:

| Arm | Opponents | Pooled median / p95 | Over 1.5 s | Over 2 s | Slowest | Refused |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 7 | 87 / 155 | 0 | 0 | 164 | 0 |
| A | 8 | 93 / 176 | 0 | 0 | 197 | 0 |
| D | 7 | 946 / 3,705 | 15 of 56 | 9 of 56 | 4,331 | 8 |
| D | 8 | 1,562 / 3,447 | 26 of 44 | 9 of 44 | 4,440 | 20 |

"Refused" means the API answered 422 ("the supplied opponent ranges overlap
too heavily to estimate equity"). That happened with the same 2 hands at 7
opponents and the same 5 at 8 in every pass, after 2.5 to 5.6 s. With D now on
for 7 opponents, someone who enters a very long all-raise history for 7
opponents can wait several seconds and then get that error. Nobody is likely
to enter 32 raises by hand, but someone could.

## Checks

All run on this branch after the changes:

- **Backend:** `pytest -q -p no:cacheprovider -m "not machine_exact"` from
  `backend` (scratch `COACH_DB_PATH`): **1,390 passed, 8 skipped,
  5 deselected**, no failures.
- **Frontend**, run again after the last CSS change: `npx.cmd tsc -b` passed;
  `node --test test/*.test.mjs` passed **25 of 25**, including the new file;
  `npx.cmd vite build` passed.
- **Reference spots:** `python -m coach.reference_spots` (no `--record`):
  **192 of 192** exact matches, unchanged.
- **Browser (ego-browser, 360 px wide):** with 3 opponents the panel started
  closed with no sideways scrolling. It opened on tap, and every field and
  button fit inside 360 px. An action was added (flop, opponent 2, bet 0.75
  pots), and the heading showed "1 entered". With the panel closed again, the
  advice still used the action, and its note was the partly-entered one, with
  3 ranges shown. With 8 opponents there was no panel, the intro was the
  random-hands one, and the advice had no ranges. Preflop with 2 opponents and
  one entered raise gave the "treated as holding random hands" note and one
  range. Enter on the focused heading opened the panel and did not ask for
  advice. No console errors or failed requests. The ego tab has 110% page zoom,
  so taps were sent as raw pointer events corrected for it. That is a test
  tool detail, not an app problem.
- **OPPO phone:** **not checked.** The phone was online at
  `192.168.68.107:5555` but locked. No PIN was entered. The screen was turned
  back off.

## How far to trust this

- **The accuracy gain is from simulated opponents.** Night 13's result (D cut
  the average cost of fold-or-continue mistakes by about 24%) was measured
  against simulated opponents with made-up playing styles. Real players may
  differ.
- **Speed is fine for typical hands up to 6 opponents and borderline at 7.**
  The 7-opponent pass is borderline, on a run labelled somewhat slow. On a
  slow PC, 7 opponents can take about 1.5 s for typical hands.
- **Long histories are slow with many opponents.** With 6 opponents they take
  about 2.1 to 2.3 s on a normal evening (morning re-test). Tonight's slower
  passes reached 3.5 to 4.2 s. With 7 opponents they reached 2.5 to 4.3 s, and
  some were refused.
- **8 opponents is off by rule, not because it is known to be too slow.** Its
  two undisturbed passes were under the limit.
- Times are measured inside one process with one math thread and exclude the
  browser and network, as before. The 7- and 8-opponent requests are synthetic
  histories built from the 3-opponent test hands.

## Evidence

- Registration: [prereg-multiway-latency-7-8-2026-12-19.md](../prereg-multiway-latency-7-8-2026-12-19.md)
- Driver: [dec19-multiway-7-8-timing.py](jobs/dec19-multiway-7-8-timing.py)
  (SHA-256 `f17abad6…40356ad`, checked by the runner before it started)
- [Timings, verdicts, long-history counts and refusals](jobs/dec19-multiway-7-8-timing.json)
- [PC checks, speed checks, counters and job log](jobs/dec19-multiway-7-8-host.json)
- Raw per-request times, logs, counters and browser screenshots are in this
  session's scratch folder, not in the repository.
