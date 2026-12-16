# Coach solver kernel plan (December 12, 2026)

Implement the night 12 fused DCFR loop as an optional numba kernel. NumPy remains the default. Preserve the float32 BLAS calls and NumPy's reduction order. Check fixed random, preflop and large trees before enabling the kernel in a process, and fall back to NumPy with one warning if import, compilation or the check fails.

## Checks

- Focused kernel, storage, launcher and solver tests. Compare regrets and strategy sums after each iteration and the final policies after the solve on at least 300 seeded trees. Test the option off in a fresh interpreter and simulate missing numba and a failed check.
- In a separate Python 3.11 environment with the two requirements files installed, run the 2,020-case night 12 sweep against the product kernel, 192 reference spots with the option on and the full portable backend suite with it on. Run the portable suite with defaults using the project interpreter. Run the default reference check again at 06:30 MYT. Keep all databases and numba caches in scratch folders.
- Exercise cold and warm numba caches across separate processes. Check cancellation and a continued solve. Never record new reference fingerprints.

## Timing

Use the night 12 paired protocol. Between 22:00 MYT December 12 and 01:00 December 13, acquire the shared timing lock and log two host checks five minutes apart. Both must report processor time below 30% and at least 1 GB free. If no checks pass, run at the end of the slot and label results noisy. Use leftover time after 02:30 if needed.

Use the same kernel environment and backend commit for both arms, one BLAS thread and scratch databases. Run `time_coach_paired.py compare` cold and `time_coach_street_change.py compare` with 24 per street, two passes each and the drivers' seeded 12-spot chunks. Compare fingerprints and report per-pass and pooled median and p95 against the 1.0 s target on all streets. Measure elapsed time from launcher start through the first answer with an empty and warm numba cache, and measure startup warmup with NumPy and numba.

Profile 24 cold turn and 24 cold river spots with numba. Report where time goes, including BLAS, equity, profile building, preflop re-solves and Python overhead. Rank three exact follow-up ideas without implementing them.

## Decisions for the owner

The linked checkout is under Codex Desktop's worktree directory. This chat's jobs, caches and databases use its assigned temporary folder.
