# B1 Coach latency

Two successive API timing runs used separate fresh processes, one BLAS worker, 16 generated spots repeated three times, and synthetic SQLite histories in temporary directories. Half of the spots used a named opponent with 150 generated hands. Flop, turn and river requests for each hand were ordered as they would arrive during entry. The cache-off control used the same code and fixtures with both caches disabled. An earlier baseline, measured before any optimization, was 897 ms preflop and 2,997 ms postflop at p95. The process and system load vary between runs, so the final comparison below places the runs back to back.

| Requests | Count | Baseline median / p95 (ms) | Cached median / p95 (ms) |
| --- | ---: | ---: | ---: |
| Preflop, all | 12 | 308 / 1,762 | 13 / 1,514 |
| Preflop, first | 4 | 419 / 1,762 | 274 / 1,514 |
| Preflop, repeat | 8 | 151 / 400 | 9 / 17 |
| Postflop, all | 36 | 1,446 / 3,787 | 29 / 2,274 |
| Postflop, first | 12 | 1,515 / 3,903 | 899 / 3,003 |
| Postflop, repeat | 24 | 1,446 / 3,367 | 17 / 45 |

The repeat-request cohort meets both targets. Across all requests, p95 still exceeds 300 ms preflop and 600 ms postflop. First-time chart/profile work and new or off-tree postflop solves remain the main costs in this sample. This synthetic workload measures the local API through ASGI, with no network round-trip.

All 48 normalized response hashes matched. Normalization excludes only reported solve time and the runtime cache-hit diagnostic. Action, amount, frequencies, EV, range report, and profile fields match exactly. A focused test also verifies that a turn request reuses its prior flop solve and that adding or deleting logged hands selects the current profile.

The exact solve cache holds four results and keys on engine state, board, both ranges, hero combo, profile inputs, and solve settings. The eight-entry profile cache hashes a single ordered SQLite snapshot and retains derived stats. The river shadow observer and projected research solves bypass the shared solve cache.

From the repository root:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:POKER_COACH_SOLVE_CACHE = '0'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py
$env:POKER_COACH_SOLVE_CACHE = '1'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py
```

## November 26 cold path

One direct profiling run used a synthetic opponent with 150 logged hands and one BLAS worker. The first named preflop request took 5.82 s under cProfile, including 1.07 s to import the solver, 0.97 s to rebuild the opponent profile, and 3.65 s to compute the locked chart policy. The first named flop request took 7.56 s, including 3.75 s for the other seat's locked preflop policy, 0.87 s for new-board equity, and 3.76 s for the full street solve including equity. Profiling shared the machine with the diagnostic and regression, so these numbers are a breakdown under load.

The server now loads charts and class equity before serving requests. A background thread prepares the default 100 bb preflop policy for both hero positions against each of the two opponents with the most logged hands. It uses the normal advisory path and only reads existing Coach profiles. An unseen postflop board still incurs an exact solve.

Three fresh processes each served 48 distinct inputs through the ASGI API with one BLAS worker and synthetic SQLite data. The set contained 12 preflop and 36 postflop requests. Each request was measured on its first use. The agent diagnostic shared the machine.

| Version | Startup (ms) | Preflop median / p95 (ms) | Postflop median / p95 (ms) |
| --- | ---: | ---: | ---: |
| Warmup off | 39 | 11 / 4,222 | 2,255 / 4,360 |
| Warmup on | 640 | 13 / 30 | 3,140 / 5,071 |
| Warmup and faster board equity | 1,099 | 7 / 56 | 1,248 / 4,939 |

All 48 advice hashes matched in both comparisons. Preflop met the 300 ms target. Postflop exceeded the 600 ms target. The timed cohort includes requests arriving while the warmup thread runs. Raw samples and process start and finish times are in [jobs](jobs/coach-48-spots.log).

For a local comparison, run from the repository root with the backend virtual environment installed:

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:POKER_COACH_SOLVE_CACHE = '1'
$control = Join-Path $env:TEMP 'poker-coach-48-unwarmed.json'
$env:POKER_COACH_WARMUP = '0'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py --suit-variants 3 --repeats 1 > $control
$env:POKER_COACH_WARMUP = '1'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py --suit-variants 3 --repeats 1 --expect $control
```

The board microbenchmark alternated the control and candidate six times in the same process. Median matrix construction dropped from 429 to 327 ms on the sampled flop, 881 to 708 ms on the exact turn, and 93 to 68 ms on the river. Both matrices and compatibility masks matched bit for bit. A separate buffer-reuse experiment in the lock fitter was slower in all four measured shapes, so the fitter stays on its prior implementation.

### Exact board-ranking experiment on the resumed run

The experiment compared two fresh API processes on the same 48 distinct spots, with warmup and the solve cache enabled, one BLAS worker and the expert diagnostic running. The candidate precomputes evaluator card pairs and filters blocked combos by their card masks. Every normalized advice hash matched.

| Version | Startup (ms) | Preflop median / p95 (ms) | Postflop median / p95 (ms) |
| --- | ---: | ---: | ---: |
| Archived control | 1,047 | 13 / 170 | 2,472 / 3,999 |
| Exact board-ranking candidate | 825 | 13 / 52 | 2,380 / 3,496 |

Six alternating matrix runs per shape matched bit for bit. Median exact turn time was 746 → 558 ms for 1,326 × 1,326 combos and 496 → 338 ms for 750 × 670 combos. The API timing reflects a single pair of sequential runs under shared load. Postflop still exceeds the target. Commit 975387d contains the exact board-ranking change. The later quiet comparison is below.

### Quiet warmup comparison

Once the diagnostic worker had exited, four fresh single-worker processes used independent synthetic SQLite databases and one fixed set of 48 first-use inputs. Each process started measuring immediately after the app became ready. The order was warmup off, on, on, off. All normalized advice hashes matched across the four runs.

| Warmup | Startup (ms) | Preflop median / p95 (ms) | Postflop median / p95 (ms) |
| --- | ---: | ---: | ---: |
| Off, first | 15 | 5 / 972 | 678 / 1,195 |
| On, first | 310 | 5 / 19 | 878 / 1,171 |
| On, second | 292 | 5 / 15 | 902 / 1,137 |
| Off, second | 24 | 6 / 903 | 648 / 1,129 |

Both warmed runs met the 300 ms preflop target. None met the 600 ms postflop target. The warmup thread was allowed to overlap first-use requests. [Run timestamps and arguments](jobs/coach-quiet-48.log)

### Independent boards and stack depths

The representative workload uses two positions, four starting depths from 25 to 200 big blinds, anonymous and two generated opponent profiles, and 36 independent postflop boards. The 48 first-use inputs include checked and bet streets as well as open, limped, and re-raised preflop pots. Both runs used one BLAS worker, fresh databases and fresh API processes. All 48 advice hashes matched.

| Street | Spots | Warmup off median / p95 (ms) | Warmup on median / p95 (ms) |
| --- | ---: | ---: | ---: |
| Preflop | 12 | 828 / 1,338 | 398 / 2,825 |
| Flop | 12 | 728 / 1,155 | 719 / 1,187 |
| Turn | 12 | 1,277 / 2,166 | 1,326 / 2,199 |
| River | 12 | 1,963 / 3,194 | 1,886 / 3,165 |
| All postflop | 36 | 1,154 / 2,693 | 1,173 / 2,927 |

The preflop target met by the 100 bb workload remains open over this wider set. This comparison includes first requests arriving during startup warmup and independent boards for each postflop advice request. [Raw timings](jobs/coach-representative.log)

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:POKER_COACH_SOLVE_CACHE = '1'
$env:POKER_COACH_WARMUP = '0'
$representativeControl = Join-Path $env:TEMP 'coach-representative-control.json'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py --representative --repeats 1 > $representativeControl
$env:POKER_COACH_WARMUP = '1'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach.py --representative --repeats 1 --expect $representativeControl
```

In a direct profile of the 12 representative preflop requests, eight first-use locked chart solves consumed 8.26 s of the 10.06 s measured under cProfile. The lock fitter accounted for 4.13 s. Anonymous requests read the public chart. Calling the exact NumPy reductions directly preserved all 48 hashes but did not improve p95 consistently across balanced runs. [Profile and timings](jobs/coach-representative-preflop-profile.log) [Balanced comparison](jobs/coach-lock-reduction-48.log)

### Real loopback HTTP

The same representative spots were measured through Uvicorn on an ephemeral loopback port and through the in-process client. Both transports matched all 48 normalized hashes with either warmup setting.

| Transport | Warmup | Startup (ms) | Preflop p95 (ms) | Postflop p95 (ms) |
| --- | --- | ---: | ---: | ---: |
| In process | Off | 15 | 1,387 | 2,981 |
| Loopback HTTP | Off | 2,797 | 1,323 | 2,991 |
| Loopback HTTP | On | 2,726 | 2,476 | 2,998 |
| In process | On | 359 | 2,364 | 2,992 |

The HTTP startup includes launching a separate interpreter and importing the application. The request timings begin once that process is listening. Use the same environment and add --http to the representative commands above. [Run log](jobs/coach-loopback-48.log)

### Overlapping exact requests

Two threads issued either the same cold turn request or two requests with the same public board and different hole cards. In four repetitions per case, each affected matrix was built once after commit 217bb54. Identical requests shared each exact street solve. Different hole cards still received two solves. Median paired elapsed time changed from 1,059 to 960 ms for identical requests and 1,111 to 1,034 ms for the two private hands on one board. Both 48-spot suites preserved all normalized advice hashes. [Before](jobs/coach-postflop-overlap-before.log) [After](jobs/coach-postflop-overlap-after.log)

### Advice after prior streets

For the 12 turns and 12 rivers in the representative set, two orders were alternated. Each final request started with either empty board and street caches or caches populated through the legal earlier hero decisions of that hand. Preflop policies were prepared in both arms. Earlier requests were given only the board available at their decision, and their latency is separate from the final request. All 24 final advice hashes matched.

| Street | Isolated median / p95 (ms) | After earlier advice median / p95 (ms) | Earlier requests median total (ms) |
| --- | ---: | ---: | ---: |
| Turn | 1,352 / 2,046 | 748 / 999 | 623 |
| River | 1,779 / 2,897 | 545 / 866 | 1,295 |

In the isolated arm, median solver time for earlier streets was 407 ms on turns and 804 ms on rivers. The populated caches brought both medians to zero. The median new-street solve used 481–483 ms. [Per-spot breakdown](jobs/coach-replay-cost.log)

### Numerical worker settings

The representative comparison used NumPy 1.26.4. At each fixed worker count, the exact-cache update preserved all 48 hashes. Switching from one to two workers changed the same nine postflop hashes on both versions, with no changes in the chosen action or amount over these spots. Reproduce a comparison with the same NumPy version and the same values for OPENBLAS_NUM_THREADS, OMP_NUM_THREADS, and MKL_NUM_THREADS. The accepted timing and hash checks use one worker for each. [Fixed-worker comparison](jobs/coach-representative-workers.log)

From the repository root, reproduce the later-street breakdown with one numerical worker.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
backend/.venv/Scripts/python.exe autopilot/overnight/profile_coach_replay.py
```

The driver creates its own synthetic history and checks matching advice hashes for the final requests. [Reproduction log](jobs/coach-replay-driver.log)

### Quick postflop recommendation

Heads-up Coach requests an approximate postflop recommendation while the existing full solver request runs. The quick card is explicitly labeled and shows the current board and pot. The full recommendation replaces it when ready and enables the hand controls. The preview uses a free check when available and compares public-card equity against an unknown hand with the effective call price when facing a bet.

Over loopback, quick p95 was 22.63 ms on 36 original and 38.38 ms on 36 representative postflop spots. The respective maxima were 26.09 and 43.54 ms. Both full 48-spot sets reproduced all advice hashes. The 600 ms target for the full solver remains open. [Timings](jobs/coach-quick-48.log)

The 48 facing-bet river stress run exposed one 687 ms preview when full and preview requests started simultaneously. The final implementation caps the preview at 160 sampled deals across all streets and starts the full request as soon as the preview arrives or after 50 ms. With browser-equivalent scheduling, facing-bet river preview p95 was 18.24 ms and the maximum was 53.28 ms. Original and representative maxima were 39.83 and 19.03 ms, with all 96 full responses matching their reference hashes. [Focused results and timing](jobs/coach-quick-budget.log)

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:MKL_NUM_THREADS = '1'
$env:POKER_COACH_WARMUP = '0'
$env:POKER_COACH_SOLVE_CACHE = '1'
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_quick.py river
backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_quick.py representative
```

### November 27 speculative input

Coach can warm the exact solve cache once a manual board draft is complete or a likely opponent action has been entered, highlighted, or focused. A changed draft cancels the browser's speculative request. If the server has already started the solve, it may finish and fill the exact cache. The confirmed action still requests the full answer from the server with the current opponent history. Auto-advance initiates the full request immediately when the last card is picked.

Two fresh host processes replayed 192 fixed decisions with one BLAS worker while the learning diagnostic was running. The candidate started a matching advice request 600 ms before the timed request on each postflop spot. This measures a deliberate pause after entry. It excludes the 600 ms lead from the confirmed request time. Both passes matched the checked-in full advice on all 192 decisions.

| Street | Spots | No speculation p95 (ms) | 600 ms lead p95 (ms) |
| --- | ---: | ---: | ---: |
| Flop | 48 | 1,284 | 412 |
| Turn | 48 | 1,840 | 1,047 |
| River | 48 | 2,450 | 1,758 |
| All postflop | 144 | 2,145 | 1,438 |

The quick preview matched the full action on 75/144 (52.08%) postflop
spots, and the action and size agreed on the same 75. Flop was 26/48,
turn was 29/48 and river was 20/48. The later quiet first-use measurement
below still exceeded 1 s p95 on all three streets. From `backend`,
reproduce the paired runs with
`./.venv/Scripts/python.exe -m coach.reference_spots --prefetch-ms 0` and
`./.venv/Scripts/python.exe -m coach.reference_spots --prefetch-ms 600`.

### Persistent exact solves across restarts

The default Coach keeps up to 160 MiB of postflop payloads in a SQLite sidecar alongside the configured hand store. SQLite pages, table indexes, and preflop payloads add to that on-disk footprint. The database stores exact policies and the inputs needed to reconstruct action EVs. It uses the full in-memory key, namespaced by the solver source and numerical environment. The Coach can compute a fresh answer when the sidecar is unavailable. Set `POKER_COACH_SOLVE_DISK_CACHE=0` to measure the in-memory cache alone.

Each pass used a fresh Python process with one BLAS worker. Six fixed spots per street were drawn from the reference set, so p95 within each street is its maximum. The restart kept only the exact-solve database. The separate hand-history database was rebuilt with the same synthetic rows and preflop policies started cold. The learning diagnostic was running during this comparison.

| Street | Disk disabled p95 (ms) | Empty disk p95 (ms) | Populated disk after restart p95 (ms) |
| --- | ---: | ---: | ---: |
| Flop | 1,984 | 1,733 | 1,010 |
| Turn | 2,664 | 2,688 | 972 |
| River | 2,504 | 2,809 | 747 |
| All postflop | 2,664 | 2,809 | 1,010 |

Every sample matched its full reference fingerprint. A separate cold pass with the disk cache enabled matched all 192. The populated disk helped repeats across restarts, with flop and pooled p95 still just over 1 s in the sample. An unreadable sidecar also produced the same full answer in a focused test.

### Exact equity and CFR profiling

Across 24 postflop inputs, cProfile attributed 8.38 s of internal time to computing CFR terminal values, 4.80 s to frequency fitting, 4.05 s to constructing equity matrices, and 2.50 s to the remainder of the CFR iteration loop. Both CFR experiments preserved the policy arrays byte for byte. Reusing buffers for regrets and terminal values raised the median unlocked solve from 661 to 695 ms, and normalizing the current strategy in place raised it from 518 to 534 ms. Both variants were dropped.

The retained equity change counts legal completions directly when all runouts are enumerated. Six alternating runs matched every control matrix and compatibility mask byte for byte. Median matrix times were 87 vs. 88 ms for a sampled flop, 161 vs. 132 ms for an exact turn, and 21 vs. 19 ms for a river. Two focused solver runs each passed 35 tests. The equity-only API pass matched all 192 reference hashes, with first-use p95 of 1,037 ms flop, 1,714 ms turn, 2,367 ms river, and 1,805 ms pooled. The learning job was still running. The sub-second target remains open and the quiet-machine run is pending.

A later fitter experiment reused the fitted policy and scaling buffers.
All 480 combinations of simulated inputs, sizes and array layouts matched
the current output exactly. Eight alternating timing passes per case
showed mixed results. The 1,100-combo row-major batch fell from 204 to
174 ms, while the 600-combo row-major batch rose from 92 to 99 ms and all
three column-major batches slowed. The host was running development replays
and a reference check. The candidate stayed out of the solver.

### Multiway public-action ranges

The opt-in API used the installed Eval7 evaluator, 20,000 draws per request, and a clean scratch database. The 64 requests covered preflop, flop, turn, and river with eight fixtures per street and per opponent count. Each active opponent had public actions. Pooled p95 was 565 ms for two opponents and 804 ms for three. The slowest observed three-opponent sample was a turn at 927 ms. Both cohorts met the 1.5 s target and the feature remains opt-in pending the owner decision.

Run `backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_multiway.py` from the repository root.

### Maximum-length multiway action histories

A scratch API run sent 32 river requests with the permitted 32 action
entries. All succeeded, and a 33-entry request returned 422. Before the
speed change, two-opponent p95 was 1,602 ms and three-opponent p95 was
3,339 ms in the presence of development replays. The synthetic pressure
histories include repeated raises to concentrate the candidate ranges.

The sampler skips draws of zero remaining cards and indexes cumulative
weights directly using the same random number and bounds. Fixed river
scores are reused within one request. The same seeded comparison matched
all 64 complete answers and all 300 sample deals. Each sample below has
16 seeded responses. Both processes shared the host with development jobs.

| Histories | Opponents | Before p95 (ms) | After p95 (ms) |
| --- | ---: | ---: | ---: |
| Typical | 2 | 754 | 613 |
| Typical | 3 | 1,499 | 819 |
| 32 actions | 2 | 1,377 | 969 |
| 32 actions | 3 | 1,997 | 1,260 |

The focused suite passed 13 tests, and the separate heads-up HTTP check
matched all 192 advice hashes. The multiway flag remains opt-in. Run the
maximum-history API check by adding `--max-history` to the command above.

### Quiet first-use reference measurements

Two fresh processes with the normal disk cache and separate synthetic databases each matched 192/192 answers. No other overnight benchmark or regression ran alongside either process. The speculative column measures the confirmed full request after a matching request started 600 ms earlier.

| Street | First-use p95 (ms) | 600 ms speculative lead p95 (ms) |
| --- | ---: | ---: |
| Flop | 1,058 | 708 |
| Turn | 1,957 | 1,286 |
| River | 2,423 | 1,610 |
| All postflop | 2,094 | 1,494 |

The first-use cohort still exceeds the 1,000 ms target on all three streets.

### Requests in hand order

Two fresh processes replayed the same 48 reference targets in separate synthetic databases. The first requested the target spot directly. The second requested the 111 earlier legal hero decisions with the board visible at each decision. Both used the default exact caches. Both matched all 48 full fingerprints. The development replays ran in the background during these samples.

| Measured target | First-use p95 (ms) | After earlier advice p95 (ms) |
| --- | ---: | ---: |
| Flop | 3,009 | 1,627 |
| Turn | 2,997 | 1,943 |
| River | 4,194 | 991 |
| All postflop | 3,162 | 1,493 |

Each street contains 16 observations, so the stated nearest-rank p95 is its maximum. The ordered cohort's pooled median was 777 ms. The 1 s target remains open for the pooled p95 in this run.

From the repository root run `backend/.venv/Scripts/python.exe autopilot/overnight/time_coach_sequence.py first-use` and repeat with `sequence`.

### Cached preflop locks across restarts

Separate fresh processes primed and reopened one 24-spot cache per arm. Both arms used the postflop disk cache. The control bypassed only the preflop disk policy lookup. Every pass matched all 24 hashes, including both warm restarts.

| Restart p95 | Preflop disk bypassed (ms) | Preflop disk enabled (ms) |
| --- | ---: | ---: |
| Preflop | 3,621 | 599 |
| All postflop | 4,086 | 711 |

The processes shared the host with two development replays. These timings describe repeated spots on a populated cache. Individual cold timings varied considerably. The disk sidecar retains up to 32 locked preflop policies in a separate table from its bounded postflop entries.

### Cache retention and recovery

A scaled scratch run exercised the normal SQLite writer and eviction query
with an 8 MiB postflop payload cap. It wrote 360 varying payloads between
125,000 and 2,900,000 bytes and 360 synthetic preflop policies. At writes
120, 240, and 360, postflop retained 8 rows and 7,125,000 payload bytes, and
preflop retained the latest 32 rows and 138,432 payload bytes. The file
held at 10,625,024 bytes across all three checkpoints. SQLite reported about
810 reusable pages and passed its integrity check at each checkpoint.

Replacing a single policy blob with invalid data caused one recomputation.
The same test with an actual full flop answer caused one recomputation with
an identical normalized response. Both returned from disk again on the next
read. The scratch result measures page reuse at a reduced cap, with the
production cap and exact advice logic unchanged.

The disk key distinguishes the Python, NumPy and Eval7 versions, CPU
identity, and configured BLAS thread and CPU dispatch settings. An upgrade
therefore repopulates the affected on-disk keys. The usual in-memory solve
path stays available when package metadata is missing.

### Two simultaneous clients

Two loopback clients sent different confirmed requests at the same time.
The competition arm started a third client on an unrelated speculative
request 50 ms earlier. Each fresh process served 24 confirmed decisions
across flop, turn, and river. All 48 confirmed answers matched. The
development replays shared the host during this comparison.

| Street | Two confirmed p95 (ms) | With competing speculation p95 (ms) |
| --- | ---: | ---: |
| Flop | 2,264 | 2,286 |
| Turn | 3,412 | 4,010 |
| River | 3,587 | 4,344 |
| All postflop | 3,510 | 4,343 |

A speculative request can compete with unrelated confirmations. The smaller
street cohorts each have eight observations, with the maximum as their
nearest-rank p95.

A candidate cancelled unrelated speculative work at the next solve boundary
when two confirmed requests were in flight. All 192 reference checks and all
48 live confirmed fingerprints passed. Under development replay load, its
two-client control and competing arms measured 4,645 ms and 6,278 ms pooled
p95. Turn improved in the competing arm, while flop and river were slower.
The baseline control also shifted from 3,510 to 4,645 ms between rounds.
The boundary cancellation candidate was dropped. An already running solve
can still consume CPU, and these timings leave the size of that effect open.

### Coach states without an advice decision

The Coach now replays the entered actions before loading an opponent profile
or constructing a solver. When it is the opponent's turn, the board needs
more cards, or the hand is complete, the response can use the replayed state
directly. The first hero decision still builds any required cold profile.

With a 192-hand synthetic profile, the same 48 status responses matched
before and after. The direct service call's cold-profile p95 fell from
576.14 to 1.59 ms, and repeat p95 fell from 11.96 to 1.73 ms. The two
cohorts each contained 24 observations. These timings exclude HTTP and
measure the non-decision responses. The midnight full suite covered
the hero path with all 192 reference answers.

### November 28 overnight postflop budgets

All 192 default response fingerprints matched. During concurrent
learning, default p95 was 3.86 s on the flop, 8.15 s on the turn and
10.20 s on the river. Preflop p95 ranged from 1.01 to 3.78 s across
arms while its budget stayed fixed, showing substantial variation in
host timing.

The 16-iteration arm recorded p95 of 0.68, 1.18 and 1.30 s by street.
It matched the full answer on 115 of 144 actions and 108 of 144
actions with size. The 48-iteration arm agreed on 134 actions and
133 exact action-size pairs. A single 48-iteration river decision
gave up 22.85 bb when evaluated using the full solve's continuation.
The iteration override is opt-in. The existing preview matched 75
actions, and the rule-based preview matched 61.

For 12 deliberately repeated 100 bb button-versus-big-blind flops,
the separate exact cache reduced p95 from 938.90 to 380.33 ms. Its
file used 28.52 MiB. An 8 MiB payload budget fit three sampled entries
and covered about 0.0000115% of uniform fresh board-and-hand draws for
one fixed line. [Full measurements and method](postflop-speed-options.md)

### December 1 cold advice and cache writes

The direct profile of 24 cold turn and river requests attributed
46.80% of observed time to CFR outside lock work, 30.10% to locks
and 17.09% to equity matrices. In the larger 24-per-street paired
repeat, the exact solver candidates fell short of the 5% rule. The
retained change packs the disk payload before checking the cache
revision under the write lock. In the ordering test, Delete all
finished while serialization was paused and the stale write
left the cache empty.

| Street | Retained cold p95 | Median paired speed-up |
| --- | ---: | ---: |
| Preflop | 0.543 s | −0.35% |
| Flop | 1.144 s | +1.78% |
| Turn | 1.795 s | +0.78% |
| River | 2.276 s | +0.04% |

The timings used the direct handler with disk caching enabled and
a fresh scratch cache per request. No learning jobs ran during the
timings. [Full profile and paired measurements](postflop-speed-options.md)

In 24 randomized synthetic contention pairs, reading the cache
revision during packing went from a p95 of 55.83 ms to 0.053 ms.
Median packing time stayed around 10 ms. [Contention measurements](postflop-speed-options.md#cache-lock-contention-follow-up)

With the memory caches cleared before an immediate identical
repeat, disk-cache p95 was 0.297 seconds on the turn and 0.189
seconds on the river. Each of the 24 repeats hit the disk cache.
[Repeat measurements](postflop-speed-options.md#immediate-disk-cached-repeats)

## December 8 speed night

Three exact changes were kept: lock fitting batched per tree depth,
board equity matrices built in two helper processes
(`POKER_COACH_EQUITY_WORKERS`, 0 turns them off), and disk-cache writes
moved after the answer. All 192 reference spots still match. Back to back
with `main`, first-use p95 went from 436 / 560 / 1,118 / 1,464 ms to
351 / 495 / 910 / 1,298 ms (preflop / flop / turn / river); the river
still misses the 1.0 s target. Server presolve of the opponent's likely
replies exists behind `POKER_COACH_PRESOLVE_WORKERS` and stays off by
default. [Results](coach-speed-result-2026-12-08.md)

## December 10 speed night

Nothing kept on by default; with default settings the Coach computes what
`main` 66812f8 computes. Depth-batched DCFR (A), a grouped lock pass (D)
and an exact equity tally with a split turn board (E) were exact (192/192)
but failed the keep rule and were reverted. Taking over a rebuild after a
logged hand (C) is in, behind `POKER_COACH_REFRESH_AFTER_LOG` (off): it
made the next request 98% faster with a 2 s gap but failed the no-gap
guard. Best open lead: E1+E2 cut the first decision after a turn card by
14.7% against `main` on a busy host; re-time it on a quiet one. Details:
[coach-speed-result-2026-12-10.md](coach-speed-result-2026-12-10.md).

## December 11 speed night

The Coach now prepares the next hand's preflop advice in the background
right after a hand is logged (on by default; `POKER_COACH_REFRESH_AFTER_LOG=0`
turns it off). The rebuild now also stops inside its preflop solve when a
request comes in. With a 2 s gap, the next hand's first answer took 10.8 ms
instead of 591 ms. With no gap, its p95 was 3.1% slower, within the guard.
E1+E2 was re-timed on a quiet host: turn street-change was 15% faster, but
river was 5-6% slower in both passes, so it is dropped for good. A numba
kernel for the DCFR loop is exact byte for byte. It makes the solve loop
27-77% faster; the report recommends adopting it later as an optional
dependency behind a setting. All 192 reference spots match. Details:
[coach-speed-result-2026-12-11.md](coach-speed-result-2026-12-11.md).

## December 12 optional solver kernel

Coach can opt into the fused numba solver with `-FastSolver`. NumPy remains
the default, and startup falls back to NumPy if the kernel cannot load or
pass the exactness check. The product kernel matched all 2,020 cases in
the fixed-seed sweep. The 24 turn and 24 river profiles point to terminal
BLAS products and equity construction as the largest remaining costs.
Cold numba p95 was 1011.3 / 2440.4 / 4246.8 / 5257.6 ms in street order.
[Results and methods](kernel-result-2026-12-12.md)
