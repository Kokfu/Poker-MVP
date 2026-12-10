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

### D. Grouped lock pass (amendment, 09:00 MYT, before any candidate is timed)

Added after profiling candidate A (lock fitting is then about a quarter of
cold time, a third of it Python per node). On top of A, with depth groups:
the lock pass of `policy` keeps each stale player's reaches in one array
and propagates them one depth group at a time (one product per group
instead of one per child), reusing the stacked rows for the strategy
cache; and `_fit_locked_level` computes one depth's lock targets
(`target_from_aggregate`) for all its nodes at once. A group's share sum
adds its members left to right, as NumPy sums fewer than 8 terms (checked
on 200,000 random sums), with zero padding after them (shares are
positive); nodes whose groups overlap or have 8 or more actions keep the
per-node targets. Proof: the same byte-for-byte test, with lock groups of
1-3 disjoint parts in random order, some actions in none, against a
reference that uses the per-node targets and pass; mutation checks on both
new paths fail it.

A and D are timed in one paired job with three arms: `main` 66812f8, A
and A+D, comparisons A vs `main`, A+D vs A (the commit before it) and A+D
vs `main`. D is kept only if A is kept and A+D passes the keep rule against
both A and `main`. If A is dropped, D is dropped with it (its lock pass
needs the groups) and reported.

### E. Exact equity tally and a split turn board (amendment, 10:10 MYT, before E is timed)

Added after A, D and C were decided. A repeat of the street-change profile
on the quiet host (09:56, `cpu_time` 8%) shows the request waiting for the
helper's turn matrix for 26% of the first decisions after a new turn card
(median 0.495 s; the matrix takes about 0.1 s) and 7% after a new river
card. Cold, the helpers build the matrices while the profile and the
locked preflop policy are computed, so little of it shows there.

- E1 (a2ef970): for a square matrix with identical combo order over fewer
  than 256 runouts, `equity_matrix` counts per pair the runouts where the
  row combo ranks strictly higher (uint8) and takes `higher - higher.T`,
  instead of the int16 subtract, sign and add per block. Same integers.
- E2 (15240e2, on E1): when the turn board is the only new matrix, its 48
  river cards are split over two helpers; the request thread adds their
  integer counts and finishes the matrix. With other boards new, nothing
  is split.
- Proof: byte-for-byte tests against the block tally (18 boards: flop with
  30 samples, sampled and full turns, rivers; the full live range, random
  combo sets that hit the board, unsorted combo order), splits into 1-3
  parts, and the helper paths (split, not split, a failed part); mutation
  checks fail them. Then the 192 reference spots from each snapshot.

Two paired measures, each with arms `main` 66812f8, E1 and E1+E2 and
comparisons E1 vs `main`, E1+E2 vs E1 (the commit before it) and E1+E2
vs `main`:

1. The cold paired job of this plan (24 spots per street, two passes).
2. The first hero decision after a new turn card and after a new river
   card, in hand order (`autopilot/overnight/time_coach_street_change.py`):
   24 turn and 24 river hands (the profile's seed-20261210 draw), each
   started with empty memory caches and a deleted scratch disk cache,
   earlier hero decisions requested untimed, then the target timed at once
   (no gap, no speculative call); 12-hand chunks, a fresh high-priority
   child per arm and chunk with the equity helpers started, seeded arm
   order, two passes (hand order seeds 1210 and 1211). Every timed answer
   must be identical in all arms.

A comparison passes if all 192 reference fingerprints match, no street of
either measure has a pooled median more than 2% slower, and either measure
has a pooled median paired speed-up of at least 5% on a postflop street
with both passes faster. E1 is judged against `main`; E2 against E1 and
against `main`, the stricter verdict deciding, and only if E1 is kept.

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
