# Coach speed plan (night 10, 2026-12-08)

Written and committed before any candidate is measured. The goal is a
shorter time from a confirmed entry to the full answer, with every full
answer unchanged.

## What must not change

- With default settings, all 192 reference spots match their checked-in
  fingerprints byte for byte (`python -m coach.reference_spots` from
  `backend`). `--record` is not used tonight.
- The solver is shared with the simulation bots. Their tests must pass
  unchanged.
- A change that moves any fingerprint may exist only behind an opt-in flag
  that is off by default, as research.

## Timing protocol (item 3 candidates)

Driver: `autopilot/overnight/time_coach_paired.py compare`.

- **Arms.** Each arm is a backend source tree: the control is a
  `git archive` of the commit before the candidate, unpacked under
  `%TEMP%/poker-speed-1208/`; the candidate is the working tree. Both use
  the same virtual environment. An arm may also set environment variables.
- **Fresh process per arm and pass.** Each child process loads the static
  chart assets, then times every request with cold memory caches (solve,
  equity, locked preflop, profile, and any cache a candidate adds) and a
  deleted scratch disk cache. The disk cache is otherwise on (the default).
  OPENBLAS, OMP and MKL each use one thread.
- **Spots.** 24 per street (preflop, flop, turn, river) drawn from the
  192 reference spots with seed 20261208. All arms time the same spots.
- **Order.** Within a pass, the spot order is a seeded shuffle (seed 1208
  + pass index), the same for every arm. The arm order within a pass is a
  separate seeded shuffle.
- **Passes.** Two passes, each in its own processes.
- **Checks.** Every answer must match its reference fingerprint, or the
  child exits with an error.
- **Statistics.** Per street and arm: nearest-rank p95 and median. Paired
  speed-up per street is `100 * (1 - median(candidate / control))` over the
  same spots, per pass and pooled over both passes.
- **Quiet host.** Timing runs only when nothing else heavy runs: no tests,
  no other timing job, no builds. Free memory and CPU load are logged at
  the start of each pass (`job.log`). The owner's desktop apps stay open;
  their load is recorded, not controlled.

### Amendment, 17:30 MYT (before any further measurement)

The first candidate's paired run showed whole-process shifts of about
35% between processes of the same arm: the unchanged control took 156 s
in pass 1 and 224 s in pass 2 for the same 96 requests. The two passes
then disagreed in sign on every street. To damp host interference, every
later timing run follows these extra steps, for all arms alike:

- each timing child raises itself to the Windows high priority class;
- nothing is written inside the OneDrive-synced repository while a timing
  job runs (writes there start OneDrive sync work); drafts go to `%TEMP%`;
- the candidate source is snapshotted to `%TEMP%/poker-speed-1208/src/`
  and timed from there.

The keep rule is unchanged. Candidate 1 is measured once more under these
steps. Both of its runs are reported, and the amended run decides.

### Amendment 2, 17:55 MYT (final protocol for tonight)

The amended run of candidate 1 still flipped sign between passes (pass 1
+28..+31%, pass 2 -14..-22% on every street): one whole process per arm
and pass is too coarse when the host drifts by a third between processes.
From now on, and for every remaining candidate:

- each pass is split into chunks of 12 spots (in the pass's seeded spot
  order); every chunk runs once per arm, each arm in its own fresh child
  process, in a seeded random arm order per chunk, so drift over minutes
  hits all arms alike;
- several arms may share one job; the comparisons are named before the
  job starts;
- the first such job measures four arms together: control (`main`),
  candidate 1 (batched lock fitting), candidate 2 (board equity matrices
  in helper processes, started with the server), and both together, with
  comparisons candidate 1 vs control, candidate 2 vs control, both vs
  candidate 1, and both vs candidate 2.

This replaces the second run as the decision for candidate 1: if it passes
here it is kept, otherwise dropped. All three runs are reported. Everything
else (spots, seeds, two passes, keep rule, quiet host, high priority,
snapshots in `%TEMP%`) is unchanged. No further protocol changes tonight.

### Amendment 3, 19:45 MYT (one more candidate, before it is measured)

Candidate 5 rebuilds an opponent's locked preflop policies in the
background right after a hand against that opponent is logged (both seats,
the logged hand's stacks and blinds), as the startup warmup already does
for the two most-used opponents. Answers cannot change: the work is the
same, and a request that arrives during the rebuild waits for it instead of
repeating it. Its effect is on the first request of the next hand, which
the cold paired protocol clears away, so it is measured in hand order
instead (`autopilot/overnight/time_coach_refresh.py`):

- for each reference opponent, the scratch database holds the first 24 of
  its 48 reference history hands; the other 24 are then logged one by one
  through `POST /api/coach/hands`, and after each one the first hero
  decision of the next hand is timed (23 per opponent, 46 per pass);
- a fresh server per arm and opponent (chunk), arm order shuffled per
  chunk (seeded), two passes; arms differ only in
  `POKER_COACH_REFRESH_AFTER_LOG` (0 or 1);
- main setting: a 2.0 s gap between logging and the next request (time to
  enter new cards); secondary: no gap.

It becomes the default only if, with the 2.0 s gap, the median paired
speed-up of those first requests is at least 5% with both passes faster,
their p95 improves, the log request's p95 is at most 5% slower, and with
no gap the first requests' p95 is at most 5% slower. Otherwise it stays
off by default and the numbers are reported.

### Amendment 3b, 19:58 MYT (second and last try of candidate 5)

The first measurement failed the rule (no-gap p95 and the log request's
p95). Revision: heads-up seats alternate every hand, so only the next
hand's seat (the opposite of the logged hand's) is rebuilt, which halves
the work and means a request for that seat waits for the rebuild instead
of computing alongside it; the rebuild is queued after the log response
has been sent. Same driver, same rule, measured once. If it fails, the
setting stays off by default.

## Keep rule for a code change

Keep a change only if all of these hold:

1. all 192 reference fingerprints match;
2. the pooled median paired speed-up is at least 5% on at least one
   postflop street (flop, turn or river);
3. no street's pooled median (preflop included) gets slower by more than 2%;
4. both passes agree on the direction: the qualifying street is faster in
   each pass.

Otherwise the change is reverted and its numbers go into the result doc.
The driver applies rules 2-4 mechanically (`keep_rule` in `summary.json`);
rule 1 is the separate 192-spot run.

## User-facing measure (item 4)

Confirmed entry to full answer, in hand order. For each sampled reference
hand, the driver sends the requests a player would send while entering the
hand: each earlier hero decision, then the confirmed hero action, then the
opponent's reply, then the hero's next decision, with the board entered as
it would be. Two settings:

- a 1.0 s "typing" gap between the confirmed hero action and the
  opponent's reply;
- no gap (the worst case).

Reported per street: p95 and median of the hero-decision requests, the
presolve hit rate for chip sizes, and one typed off-chip amount. A
separate check measures whether confirmed requests get slower while
presolves run.

### Presolve default

The presolve arms (workers 0 and 1) run in hand order with the 1.0 s gap,
two passes, a fresh server process per arm and pass, and the same hands in
both arms. The default becomes 1 worker only if:

- the keep rule above holds for the hero-decision requests, paired by
  request (median paired speed-up at least 5% on a postflop street, no
  street more than 2% slower, both passes agree);
- the per-street p95 of those requests improves; and
- in the contention check, confirmed requests that do not match a presolve
  are at most 5% slower at p95 with presolves running than without.

Otherwise the default stays 0 and the numbers are reported.

## Target

p95 at or below 1.0 s on each street in the first-use reference
measurement (`python -m coach.reference_spots`, disk cache on, fresh
scratch cache). One night may not reach it. A miss is reported as a miss.

## Order of work

1. Baseline on `main` (item 1): first-use 192 spots, with a 600 ms lead,
   `time_coach_sequence.py first-use` and `sequence`, and a cProfile
   breakdown of 12 cold requests per postflop street.
2. Item 3: exact-preserving candidates, largest profiled component first,
   one commit per kept change with its paired numbers.
3. Item 4: server-side presolve of the opponent's likely replies behind
   `POKER_COACH_PRESOLVE_WORKERS` (default 0 until it passes).
4. Item 5: results, the 06:30 checks and the morning summary.
