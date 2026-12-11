# Compiled-kernel feasibility (night 12, 2026-12-11)

Research only: nothing under `backend/` imports the prototype, and
`requirements.txt` is unchanged. Script:
[kernel_feasibility.py](kernel_feasibility.py). Environment: a throwaway
venv under `%TEMP%/poker-speed-1211/venv-numba` with numba 0.68.1,
llvmlite 0.50.0 and NumPy 1.26.4 (the project's version, pinned so the
comparison is against the same NumPy code). Host: i5-13420H (AVX2 + FMA3,
no AVX-512), Python 3.11, `OPENBLAS_NUM_THREADS=1`.

## What was compiled

Two variants of `solver.cfr.RangeSolver`, both as numba `njit` kernels
without `fastmath`. The float32 BLAS products in `_terminal_values` stay
in NumPy, as the brief asks.

- **Per-node kernels (`NodeKernelSolver`):** one compiled call per node for
  the current strategy (regret matching), the lock fit (group target plus
  `fit_frequencies`) and the regret and strategy-sum update. The Python
  loop over nodes stays.
- **Fused kernels (`FusedSolver`):** per traverser, one compiled call
  computes that player's current strategies with locks and its reach for
  every node, and one does the whole backward pass with the regret and
  strategy updates. This covers the preflop re-solve's iteration loop too
  (the same `RangeSolver` runs it, 169 classes, 250 iterations).

## Exactness: byte for byte, with conditions

Every check compares regrets and strategy sums after every iteration, then
the final policy, as raw bytes against `RangeSolver`.

| Check | Node kernels | Fused kernels |
|---|---|---|
| 240 random trees (night 11's generator: 1-400 combos, signed zeros, empty reach, random lock groups) + 8 preflop chart trees at 40 iterations | 248/248 exact | 248/248 exact |
| 5 preflop chart trees at the full 250 iterations | 5/5 | 5/5 |
| 40 trees with 400-1,326 combos | 40/40 | 40/40 |
| Same three checks again with kernels loaded from numba's on-disk cache | all exact | all exact |
| 2,000 more random trees + 20 preflop trees (seed 1212, 00:07 Dec 12) | 2,020/2,020 | 2,020/2,020 |
| 192 reference spots with every `RangeSolver` the Coach builds replaced (`kernel_feasibility.py reference`) | not run | 192/192 fingerprints, eight runs |

Where it differs, and why:

- **Summation order.** NumPy 1.26's float64 sum along a contiguous axis is
  `0.0 + pairwise_sum(x)`: blocks of 8 accumulators up to 128 terms, split
  in halves (rounded down to a multiple of 8) above that. Across rows it
  starts at 0.0 and adds rows in order. A kernel must copy this exactly. A
  plain sequential loop breaks 13 of 32 test cases. Starting the sum at
  `a[0]` instead of `0.0` differs in 53% of 20,000 random sums.
- **`fastmath=True`** breaks 30 of 32 cases, from the first iteration.
  It reorders the sums and contracts multiply-adds into FMA. Without
  `fastmath`, LLVM does neither, and nothing else differed.
- **Above 8,192 terms** NumPy sums in 8,192-term buffer chunks, which the
  copy does not do (715 of 20,000 sums over 8,229-20,000 terms differ). The
  solver never sums more than 1,326 terms, so this does not apply. A guard
  would still be needed if a kernel were ever reused elsewhere.
- **Signed zeros:** `np.maximum(-0.0, 0.0)` is `+0.0` and a sum of `[-0.0]`
  is `0.0`; the kernels reproduce both.
- **numba's `cache=True`** crashed (access violation) when a second
  process loaded a cached *self-recursive* function. The pairwise sum was
  rewritten with an explicit stack, after which the cache loads and stays
  exact. It is a stability risk to keep in mind for any adoption.

The exactness rests on copying NumPy's internal summation order. It is
the same on this host for NumPy 1.26.4. A NumPy upgrade, or a CPU path that
NumPy dispatches differently, could change NumPy's side without changing
the kernel's. The CI note about AVX-512 runners rounding some sums
differently is the same kind of risk, and nothing here was run on an
AVX-512 machine. Any adoption needs a start-up or CI self-check that
compares the kernel with `RangeSolver` on a few trees and falls back to
NumPy if they differ.

## Speed (quiet host, 22:50-23:00 Dec 11)

The quiet gate passed: two checks 5 minutes apart, `cpu_time` 13% / 19%,
free 2,160 / 1,710 MB.

**Solve loop in process** (`kernel_feasibility.py speed`): 5 random 100bb
trees per street, median of 5 solves each, kernels compiled first. Flop
has 900 combos and 60 iterations, turn 600 and 70, river 300 and 80 (the
bot's iteration counts). The preflop re-solve is the depth-100 chart tree,
169 classes, 250 iterations, with random locks.

| Solve | NumPy | Node kernels | Fused kernels | Fused speed-up |
|---|---|---|---|---|
| Flop | 0.287 s | 0.218 s | 0.202 s | 26.9% |
| Turn | 0.202 s | 0.138 s | 0.127 s | 41.7% |
| River | 0.207 s | 0.121 s | 0.079 s | 62.0% |
| Preflop re-solve | 0.503 s | 0.126 s | 0.079 s | 76.7% |

Speed-up is the median per-tree ratio. The preflop re-solve shrinks the
most because its cost is mostly fixed NumPy call overhead per node and
iteration, which compiled loops remove. Flop gains least because the BLAS
products, which stay in NumPy, are a larger share there.

**End to end** (extra, indicative only): the first-use 192 reference spots
in the numba venv, NumPy solver against the fused kernel, one run each.
Set 1 ran in ABBA order (22:52-23:00 Dec 11); set 2 in BAAB order after a
new quiet check (00:01-00:07 Dec 12, `cpu_time` 16%). All eight runs
matched 192/192.

| Median (p95), ms | NumPy (A) | Fused (A) | Fused (B) | NumPy (B) |
|---|---|---|---|---|
| Preflop | 19.6 (698) | 20.6 (231) | 17.1 (244) | 16.6 (349) |
| Flop | 520 (901) | 518 (783) | 356 (688) | 365 (535) |
| Turn | 919 (1,618) | 721 (1,374) | 545 (991) | 593 (1,102) |
| River | 1,107 (2,239) | 806 (1,739) | 623 (1,085) | 762 (1,703) |

| Set 2, median (p95), ms | Fused (C) | NumPy (C) | NumPy (D) | Fused (D) |
|---|---|---|---|---|
| Preflop | 16.3 (229) | 14.0 (376) | 16.6 (424) | 18.5 (115) |
| Flop | 266 (452) | 365 (694) | 362 (592) | 292 (521) |
| Turn | 398 (759) | 550 (1,035) | 521 (1,076) | 417 (797) |
| River | 501 (1,009) | 807 (1,537) | 727 (1,365) | 483 (965) |

Median speed-up of the fused kernel within each adjacent pair (A, B, C, D):

| Street | A | B | C | D |
|---|---:|---:|---:|---:|
| Flop | 0.3% | 2.4% | 26.9% | 19.3% |
| Turn | 21.5% | 8.2% | 27.5% | 19.8% |
| River | 27.2% | 18.2% | 37.9% | 33.5% |

Turn and river were faster in all four pairs; flop in all four, but by
very different amounts. The preflop median is a cache hit either way
(14-21 ms; the kernel's was 0.5-2.3 ms higher in all four pairs). The preflop
p95, which includes the locked re-solves, was lower with the kernel in all
four pairs. Runs drifted (NumPy A against NumPy B differs by 30% on flop),
so these are two indicative sets, not a paired measure by the plan's rule.

## Cost

- **Wheels:** numba 0.68.1 and llvmlite 0.50.0 have cp311 `win_amd64`
  wheels (2.8 MB and 41.9 MB) and manylinux x86_64 wheels for the CI
  runner (3.8 MB and 59.7 MB). numba 0.68 accepts NumPy 1.22-2.5, so the
  project's NumPy 1.26.4 stays.
- **Install size:** 149 MB extra on disk (llvmlite 117 MB, numba 32 MB).
  The launcher installs `requirements.txt` on first start
  (`scripts/start-coach.ps1`), so that first start downloads about 45 MB
  more.
- **First-start delay** (`kernel_feasibility.py compile`, fresh process,
  first solve):

  | | Node kernels | Fused kernels |
  |---|---|---|
  | numba import | 0.37-0.41 s | 0.37-0.50 s |
  | no cache: first solve (compiles) | 2.95 s | 3.46 s |
  | `cache=True`, first start (compiles, writes the cache) | 3.10 s | 3.81 s |
  | `cache=True`, later start (loads the cache) | 0.35 s | 0.29 s |
  | whole process, later start | 0.77 s | 0.66 s |

  Without precompiling, the first Coach request after each server start
  would pay 3-4 s once, or about 0.3 s once with the cache. The server's
  startup warmup could compile in the background instead. The cache
  directory must be writable (`NUMBA_CACHE_DIR`), and it is invalidated
  when numba or the kernel source changes.
- **CI:** the install step grows by about 64 MB of wheels. Tests would
  need the exactness self-check on the runner. Its AVX-512 CPUs already
  round some NumPy sums differently, so a kernel that copies the AVX2
  order might not match NumPy there. That would need its own marker,
  like `machine_exact`. The rest of CI runs the NumPy path unchanged if
  the setting stays off by default.
- **Maintenance:** about 400 lines of kernels and solver classes that duplicate
  `RangeSolver` logic and NumPy's summation order. Any change to
  `cfr.py` (discounting, lock fitting) has to be made twice and re-checked
  byte for byte.

## Recommendation

**Adopt, as an optional dependency behind a setting (off by default), as
a later night's item.** The fused kernel is exact byte for byte on every
check run here, including all 192 reference spots. It makes the solve loop
27-77% faster, and in two indicative end-to-end sets it made turn
first-use medians 8-28% faster and river 18-38% faster. That is the clear, exact path the
brief asks for, on turn, river and the preflop re-solve. Flop gains are
small because the BLAS products dominate there.

Conditions for that item:
1. numba stays out of `requirements.txt` unless the owner adds it.
2. The setting loads the kernel only if numba imports and a start-up
   self-check on a few trees matches `RangeSolver` byte for byte;
   otherwise it falls back to NumPy. The check is cheap: the 2,020-case
   sweep, both variants against NumPy, took 42.7 s, about 21 ms per case.
   A handful of small trees costs well under 0.2 s once the kernels are
   compiled.
3. Compile in the startup warmup with `cache=True`.
4. Run the plan's paired timing rule before any default change.

Adding the dependency is the owner's decision. This report changes no
requirements and no product code.
