# Coach speed plan (night 11, 2026-12-10)

Written and committed before any candidate is measured. Night 10's plan
([coach-speed-plan-2026-12-08.md](coach-speed-plan-2026-12-08.md), with its
amendments) stays in force where this plan does not change it. Tonight's
goal is the river first-use p95 (the only street over the 1.0 s target) and
the two slow moments the night-10 result names: the first decision after a
new turn or river card, and the first hand after logging a hand.

## What must not change

- With default settings, all 192 reference spots match their checked-in
  fingerprints byte for byte (`python -m coach.reference_spots` from
  `backend`). `--record` is not used.
- The simulation bots share the solver, so their tests must pass
  unchanged.
- Anything that moves a fingerprint may exist only behind an opt-in flag
  that is off by default, as research.
- Presolve's default is not re-tested tonight (it failed a pre-written
  rule on night 10; turning it on is the owner's call).

## Timing protocol (cold paired candidates)

Night 10's final protocol (amendment 2), unchanged:
`autopilot/overnight/time_coach_paired.py compare`.

- Arms are backend source trees: `git archive` snapshots for commits,
  `%TEMP%/poker-speed-1210/src/` snapshots for candidates. Same virtual
  environment, one BLAS thread.
- 24 reference spots per street (seed 20261208 draw), two passes (seeds
  1208 and 1209 for the spot order), each pass split into 12-spot chunks;
  every chunk runs once per arm, each arm in a fresh high-priority child
  process, in a seeded random arm order per chunk.
- Every request is a cold first use (memory caches cleared, scratch disk
  cache deleted), and every answer must match its reference fingerprint.
- No writes inside the OneDrive-synced repository while a timing job runs;
  nothing else heavy runs; free memory and CPU load are logged at the start
  of each pass.

### Quiet host (fixed before any measurement)

Tonight's run started in the daytime. The first baseline step showed that
night 10's load figure (`cpu_load`, the WMI `LoadPercentage`) can read
1-34% while the processor-time counter reads 64-100%: other agents' tests,
previews and screenshot captures were running, and the first-use run took
3:01 min against 1:40 on night 10. That run was stopped and is not used.
From now on:

- the drivers and job scripts also log `cpu_time`, the 5-second average of
  `\Processor(_Total)\% Processor Time`;
- a timing job starts only after two checks 5 minutes apart both show
  `cpu_time` under 30% and at least 1 GB free (`%TEMP%/poker-speed-1210/bin/quiet.sh`);
  the wait is logged;
- a paired job that has started runs to the end (its arms are interleaved,
  so drift hits them alike), but a pass whose start shows `cpu_time` of 50%
  or more is reported as such.

## Keep rule for a code change

Unchanged from night 10. Keep a change only if:

1. all 192 reference fingerprints match;
2. the pooled median paired speed-up is at least 5% on at least one
   postflop street;
3. no street's pooled median (preflop included) is more than 2% slower;
4. both passes are faster on the qualifying street.

Each candidate is judged against the commit before it and against
tonight's `main` (66812f8); both are reported, and if they disagree the
stricter verdict decides. For the first candidate the two are the same
commit, so one comparison serves both.

## Candidates and their measures

### A. Depth-batched DCFR (item 3)

Regrets, strategy sums and uniform strategies of the decision nodes are
stored stacked per tree depth, grouped by player and action count (no zero
padding, so a -0.0 can never become +0.0); the current strategies, the
forward reach pass, the backward pass and the regret update then run one
NumPy call per group instead of one per node. Only the plain `RangeSolver`
uses the groups; subclasses keep the per-node loop.

- Proof first: a test over many random trees, range sizes (1 to 400
  combos), locks, signed zeros and empty reach compares every iteration's
  regrets and strategy sums and the final policy byte for byte with the
  per-node loop, plus the locked preflop chart tree.
- Then the 192 reference spots, then the cold paired timing (two arms:
  `main` and the candidate). Keep rule above.

### B. Card-independent work when a street closes (item 4)

Gate, decided before building: item 1's hand-order profile of the first
hero decision after a new turn card and after a new river card (12 each).
The card-independent part is the work that does not need the new card:
building the next street's tree, its lock targets (`tree_locks`), the
profile and locked preflop policy lookups and the previous streets' solves
and range updates. If that share is under 15% of those requests' time, the
item is logged and skipped.

If it is built, answers must be identical, and it is measured in hand
order: each sampled hand is entered request by request; the request whose
reply is `need_board` (the opponent's call or check closed the street)
starts the background work; after a gap the first hero decision on the new
street is timed. Arms differ only in the setting (off/on), a fresh server
per arm and 12-hand chunk, seeded arm order, two passes. It becomes the
default only if, with a 2.0 s main gap, the median paired speed-up of
those first decisions is at least 5% with both passes faster and their p95
improves; the `need_board` request's p95 is at most 5% slower; and with no
gap the first decisions' p95 is at most 5% slower. Otherwise it stays off
by default and the numbers are reported.

### C. Rebuild after a logged hand, with take-over (item 5)

A new design, not a third run of night 10's code: when a request for the
seat being rebuilt arrives while the background rebuild runs, it takes
over the rebuild's result instead of computing alongside it: the profile
is built once (the request reuses the rebuild's profile, or the rebuild
reuses the request's), the locked preflop policy is computed once, and the
log request does no extra work (the rebuild is queued after the response).

Measured once with amendment 3's driver (`time_coach_refresh.py`) and rule:
with the 2.0 s gap, the median paired speed-up of the next hand's first
request is at least 5% with both passes faster and its p95 improves, and
the log request's p95 is at most 5% slower; with no gap the first
requests' p95 is at most 5% slower. It becomes the default only if it
passes; otherwise it stays off by default and the numbers are reported.

## Target

p95 at or below 1.0 s on each street in the first-use reference
measurement (`python -m coach.reference_spots`, disk cache on, fresh
scratch cache). A miss is reported as a miss.

## Order of work

1. Baseline on `main` (item 1): first-use 192 spots with and without a
   600 ms lead, `time_coach_sequence.py first-use` and `sequence`, the
   refresh driver's hand order with the setting off, and cProfile of 12
   cold river requests and of 12 first decisions after a new turn card and
   12 after a new river card in hand order.
2. This plan (item 2).
3. Candidate A, then B (or its skip), then C.
4. Results, before and after back to back, the 06:30 checks and the
   morning summary.
