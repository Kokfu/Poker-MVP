# Optional Coach solver kernel (December 12–13, 2026)

NumPy remains the default. With `POKER_COACH_SOLVER_KERNEL=numba` and numba 0.68.1 installed, the Coach runs four fixed trees through both kernels before accepting requests. It compares regrets, strategy sums and final policies byte for byte. If loading, compiling or checking the kernel fails, the Coach logs the reason once and selects NumPy. The terminal-value products and final policy use the same NumPy code in either mode.

## Exactness and validation

| Check | Result |
| --- | --- |
| Startup self-check | Four fixed trees passed, including a 1,326-combo range and a signed-zero case |
| Focused solver and Coach regression | 39 passed in 31.67 seconds |
| Lock cache, kernel and launcher tests after the compatibility fix | 22 passed in 150.73 seconds |
| Night 12 sweep rerun against the product path | 2,020/2,020 exact in 86.05 seconds after fixing lock compatibility, seed 1212 |
| Real launcher smoke test | Default used NumPy and the page returned HTTP 200. FastSolver used numba and matched the full fingerprint of river-1-02. |
| 192 reference spots with numba | 192/192 exact |
| Full portable suites, NumPy and numba | NumPy: 1277 passed, 8 skipped, 5 deselected, 8 warnings in 771.53s (0:12:51). numba: 1283 passed, 2 skipped, 5 deselected, 9 warnings in 694.67s (0:11:34). |
| Morning default reference check | Did not start. Free memory checks were 343–789 MiB. The overnight prompt requires 2,048 MiB. |

The opt-in regression found that compiled lock tables could stay stale when a caller cleared the solver lock dictionary. The solver now retains its current values and continues with NumPy when those tables are stale. The existing cache regression and a new test covering a mid-solve lock change both passed.

The sweep reused night 12's data generator. It covered 2,000 randomized trees and 20 preflop chart trees, including node locks, empty reach, signed zeros and asymmetric ranges. It compared regrets and strategy sums after every iteration and the final policies as raw bytes. [Sweep summary](jobs/dec12-13b-sweep.json)

## Paired timings and startup

The paired runs use the same backend snapshot and Python environment in both arms. The 1.0 s target applies to advice latency. [Host checks](jobs/dec12-13b-host-checks.json)

### Cold advice (quiet)

Pooled numba p95 exceeded the 1.0 s target on preflop, flop, turn, river.

Each cell is median / p95 in milliseconds.

| Pass | Street | NumPy | numba | Paired median gain | numba p95 ≤ 1.0 s |
| --- | --- | ---: | ---: | ---: | --- |
| pass1 | preflop | 170.4 / 3359.4 | 206.3 / 996.6 | 25.54% | Yes |
| pass1 | flop | 4475.2 / 5486.5 | 1547.7 / 2405.8 | 54.99% | No |
| pass1 | turn | 6188.8 / 8301.4 | 2433.7 / 4157.0 | 54.65% | No |
| pass1 | river | 6758.2 / 10774.4 | 2340.3 / 4830.1 | 56.50% | No |
| pass2 | preflop | 245.5 / 3217.3 | 218.3 / 1013.3 | 26.48% | No |
| pass2 | flop | 4504.9 / 5718.4 | 1463.5 / 2440.4 | 55.44% | No |
| pass2 | turn | 6238.9 / 8299.4 | 2457.4 / 4297.2 | 54.78% | No |
| pass2 | river | 6656.1 / 10631.8 | 2333.8 / 5257.6 | 52.56% | No |
| pooled | preflop | 218.1 / 3229.8 | 218.2 / 1011.3 | 26.41% | No |
| pooled | flop | 4492.3 / 5718.4 | 1479.4 / 2440.4 | 55.13% | No |
| pooled | turn | 6188.8 / 8301.4 | 2433.7 / 4246.8 | 54.78% | No |
| pooled | river | 6656.1 / 10774.4 | 2333.8 / 5257.6 | 55.68% | No |

Every timed request matched the checked-in fingerprint. [cold summary](jobs/dec12-13b-cold.json)

### After a new board card (quiet)

Pooled numba p95 exceeded the 1.0 s target on turn, river.

Each cell is median / p95 in milliseconds.

| Pass | Street | NumPy | numba | Paired median gain | numba p95 ≤ 1.0 s |
| --- | --- | ---: | ---: | ---: | --- |
| pass1 | turn | 2063.2 / 3176.0 | 1151.9 / 2045.3 | 34.70% | No |
| pass1 | river | 832.8 / 2520.1 | 400.1 / 1286.3 | 51.96% | No |
| pass2 | turn | 2064.1 / 3088.0 | 1182.7 / 2019.2 | 31.24% | No |
| pass2 | river | 837.0 / 2630.7 | 390.2 / 1430.8 | 49.92% | No |
| pooled | turn | 2064.1 / 3176.0 | 1162.5 / 2045.3 | 31.97% | No |
| pooled | river | 835.0 / 2630.7 | 390.4 / 1311.7 | 50.95% | No |

Timed fingerprints: all matched across arms. [street-change summary](jobs/dec12-13b-street-change.json)

### Launcher and warmup (quiet)

Launcher measurements use the same saved river spot and a new server process for each mode.

| Mode | Launcher to ready | First request | Launcher to first answer | Lifespan to ready | Warmup incl. profiles |
| --- | ---: | ---: | ---: | ---: | ---: |
| numpy | 18775.2 ms | 24618.4 ms | 43393.6 ms | 81.1 ms | 9780.7 ms |
| numba-empty | 34914.8 ms | 4960.4 ms | 39875.2 ms | 15522.7 ms | 18063.1 ms |
| numba-warm | 15230.6 ms | 4462.4 ms | 19693.0 ms | 2070.2 ms | 4463.3 ms |

[startup summary](jobs/dec12-13b-startup.json)

## Where the time goes

These are shares of wall time for 24 cold turn and 24 cold river spots under cProfile, with numba active and equity helpers and disk caching disabled. This keeps the equity work visible to the profiler. All 48 fingerprints matched. Times under cProfile include instrumentation overhead. [Profile summary](jobs/dec12-13b-profile.json)

| Work | Turn | River |
| --- | ---: | ---: |
| Terminal BLAS products and input/output arrays | 33.85% | 37.11% |
| Equity matrices and hand ranks | 32.15% | 28.85% |
| Profile reads and building | 9.95% | 10.28% |
| Fused passes and dispatch | 20.09% | 19.57% |
| Locked preflop re-solve, exclusive | 0.33% | 0.32% |
| Other, including request and solver setup | 3.63% | 3.86% |

The locked preflop re-solve used 3.17 seconds on turn and 5.09 seconds on river inclusive, or 10.3% and 9.3% of profiled time. Its BLAS and fused passes are counted in those rows above. Within the terminal function, cProfile attributes the NumPy products and array bookkeeping to the same call. The Python wrappers for the fused loop and player dispatch had about 0.37 seconds of self time on turn and 1.16 seconds on river.

1. Reuse the terminal-value output and reach-gather buffers across iterations. Keep the same float32 BLAS calls, shapes, strides and arithmetic order. Start with allocation counts and only keep it if a paired run shows a gain.
2. Reuse exact rank vectors for identical completed boards encountered on different paths. Preserve card ordering and the existing equity reduction. Measure overlap and memory use first, since wholly new boards will miss.
3. Resume profile construction from an exact snapshot at a known hand-log revision. Replay subsequent hands in order and invalidate the snapshot on deletion or revision changes. Compare profile fields and advice fingerprints before timing.

The ideas above are ranked by expected opportunity with the kernel enabled. No follow-up optimization was implemented.

## Enable or turn off

From the project folder, run:

```powershell
backend/.venv/Scripts/python.exe -m pip install -r backend/requirements-kernel.txt
powershell -ExecutionPolicy Bypass -File scripts/start-coach.ps1 -FastSolver
```

For a direct server start, set `$env:POKER_COACH_SOLVER_KERNEL = 'numba'` before starting it. Open `/api/coach/storage` on the running Coach and look for `"solver_kernel": "numba"`. If it shows NumPy after opting in, check `solver_kernel_fallback_reason`. To return to NumPy, restart without `-FastSolver` and clear the setting, or set it to `numpy`.

## Reproduce

Run inside the branch's `backend` with a scratch `COACH_DB_PATH`, `NUMBA_CACHE_DIR` and `TEMP`/ `TMP`. Use the disposable environment for the numba test, both reference modes and both timing arms.

```powershell
$env:OPENBLAS_NUM_THREADS = '1'
$env:OMP_NUM_THREADS = '1'
$env:POKER_COACH_SOLVER_KERNEL = 'numba'
& $kernelPython -m pytest -q -p no:cacheprovider test_solver_kernel_numba.py test_coach_launcher.py test_coach_launcher_kernel.py
& $kernelPython -m coach.reference_spots --progress
& $kernelPython -m pytest -q -p no:cacheprovider -m 'not machine_exact'
Remove-Item Env:POKER_COACH_SOLVER_KERNEL
& $projectPython -m pytest -q -p no:cacheprovider -m 'not machine_exact'
& $kernelPython -m coach.reference_spots --progress
```

The job scripts in the scratch folder are `sweep.py`, `cold_advice_profile.py`, `launcher-bench.py` and `timing-controller.py`. The timing controller calls the product checkout's existing drivers with two identical backend snapshots. A scratch Python startup hook selects and warms the requested kernel before the timed requests. The street-change driver has no per-arm setting switch, so the hook selects that arm from its snapshot path.

## Outstanding

- default references
