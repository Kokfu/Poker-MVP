# Poker Coach handover · 12 December 2026

## 13e.1 · Recovery fixes, December 12

- Through 13d, a valid folded hand could include undealt board cards or opponent cards. Export and restore now replay stored folds and use only the dealt board and no reveal. Live rows and raw SQLite snapshots retain the originals. New log and JSON validation remain strict.
- After erasing a hand or opponent, old copies are purged and a new verified snapshot is attempted after commit if hands remain. A failure leaves the erase effective and reports a backup error. An empty history gets no replacement copy.
- All four new regression cases failed before these fixes. Afterward, 74 focused backend tests and five separate launcher and presolve tests passed. All 26 frontend tests, the TypeScript and production build, dependency checks and Git whitespace checks passed.
- A separate synthetic upgrade used the actual 13d checkout to log two folds with unused cards. In 13e.1 both exported, a repeat import skipped existing rows, and the original rows were unchanged. Deleting the new opponent replaced two snapshots with one. Restoring it recovered both older hands without the deleted opponent.
- Full 13e.1 backend regression passed on December 12 at 21:00 MYT. All 1,304 tests passed, with zero skips and eight dependency deprecation warnings in 1,616 seconds. The run used temporary Coach data and backups, below-normal priority and one BLAS thread. See `%TEMP%/poker-1212-13e1/regression-203350.log`. The 1,300-test run below predates these fixes. Recheck the combined branches before integration.

## 13e · Coach data recovery

Worktree `C:/Users/kokfu/.codex/worktrees/poker-1212-coach-recovery/poker-analyzer-mvp` on `codex/coach-data-recovery`. The clean starting point was the verified 13d commit `c2a5fe776883973f05138ba3a5b2be9a6bc766f6`. No overnight work was merged.

### Behavior and defaults

- [Recovery guide](docs/coach-recovery.md) covers local browser drafts, explicit resume, stale and unreadable entries, unavailable storage, same-ID retries and recovery when a live database cannot open. Unconfirmed requests are saved before POST. No background resubmission. Browser storage is separate per origin, database and hand.
- **Saved data** offers Coach JSON v1 export, preview and atomic merge up to 10,000 hands or 16 MiB. SQLite snapshots use online backup, integrity and foreign-key checks, digest verification and replay. Restore only merges missing Coach hands. The original database and unrelated drill records stay in place. Duplicate identities with conflicting data fail closed. The additive tables preserve legacy rows and 13d retry IDs.
- The first save and subsequent saves at least 15 minutes apart create snapshots. Five copies per database path live outside the checkout by default. Each history erase purges all managed copies first. After a partial erase Coach attempts a verified snapshot of the remaining hands. The UI also removes relevant drafts from the current browser. Raw API clients must handle their own browser data. Erase cannot reach old backup locations, cloud history, exported files, other origins or active practice sessions.
- The trusted boundary is the host computer. The launcher uses its existing loopback and Private-interface sockets. Vite marks remote clients. Compose shares a network namespace and keeps both published ports on loopback. LAN guests have anonymous advice and session-only heads-up practice. Local users and processes have owner access. See [security notes](SECURITY.md) before using another proxy.

### Verification

Only synthetic data under temporary paths, an isolated backup root and fresh Chromium profiles were used. Backend commands used the main venv interpreter from this worktree's backend, one BLAS thread and below-normal priority. Logs and browser proof are in `%TEMP%/poker-1212-13e/`.

- Focused `python -m pytest -q -p no:cacheprovider` runs passed with 20 tests in 5.02 s, 75 in 64.52 s and 18 in 4.55 s. The initial full run had 1 failure, 1,295 passes, 2 skips and 8 warnings in 800.08 s. An old test assumed exactly five SQLite connections. The first automatic snapshot opens four more. The revised test checks all nine close, including nested handles. The launcher cases skipped before the build.
- Final focused run with `-rs test_coach_advice_cache.py::test_coach_store_closes_sqlite_connections_after_each_operation test_coach_recovery.py test_coach_completion.py test_coach_launcher.py test_coach_presolve_start.py test_practice_table.py` passed 36 tests in 14.94 s, including both launcher cases. Each focused run had 8 warnings and no failures or skips.
- Final full `python -m pytest -q -p no:cacheprovider -rs` exited 0 at 15:03:55 MYT. **1,300 passed, 0 failed, 0 skipped, 8 dependency deprecation warnings in 925.82 s (15m 25s)** including research, machine-exact and launcher tests. See `final-regression.log`. This exceeds the 873 passes in autopilot report step 19. The 13d collection had 1,288 tests. This work adds 12. No separate 192-spot benchmark or overnight timing run was started.
- `npm.cmd ci` installed 27 packages only in this worktree. `npx.cmd tsc -b` passed in 2.99 s. `node --test test/*.test.mjs` passed 26 tests in 3.22 s with zero failures or skips. `npm.cmd run build` passed in 2.42 s. `pip check`, `docker compose config --quiet`, launcher PowerShell parsing and `git diff --check` passed.
- Chromium at desktop and 360 px verified keyboard cards, partial flop recovery, undo, sizing and fold. After a committed save response was deliberately dropped, restarting both Chromium and the actual launcher produced a byte-identical retry, one row and no remaining draft. Also checked stale and corrupt drafts, guest controls, backup, restore preview, export, repeat preview, import and all three erase scopes including cancellation. The only console error was the intentionally dropped response.
- Two independent Python processes wrote 12 shared retry IDs and 24 distinct identical hands alongside one seed hand. All five retained snapshots verified. After moving aside only the synthetic live file, restoring to an empty database recovered 37 hands, repeat preview skipped 37 and erase purged the snapshots. The backend suite also exercises corrupt copies, invalid imports, a forced mid-transaction failure and legacy migration.
- Tests used a synthetic LAN ASGI peer plus two different loopback source addresses against both launcher ports and the actual Vite proxy. Forging localhost did not grant guest access. No LAN sharing, physical phone or Docker container run. Compose configuration validation alone does not test Docker networking.

### Integration and owner choices

- Individual `git apply --check` dry runs on overlapping files passed for 13a `09ef202` (multiway and main), 13b `16ff2f9` (README, main and launcher) and 13c `5565396` (main). Recheck their final tips together. Preserve 13b's optional kernel fields on the owner-only storage endpoint and its launch arguments. 13c's separate multiway practice database and routes need their own access and retention review. The 13e controls cover heads-up Coach only. No solver, strategy or accepted research schema changes here.
- Confirm the five-copy, 15-minute policy and host-only trust model before release. Imports append missing rows in source order, so backfilling can affect recent reads. Separately upgraded clones of pre-ID data may carry different identities. A new backup root or database path requires separately managing the prior folder. No blocking implementation decisions remain.

## 13d baseline

`codex/coach-correctness` was committed as `c2a5fe7` on top of `d8a16f1`. The baseline includes the [night 12 work log](autopilot/overnight/progress-2026-12-11.md) and [Coach speed results](autopilot/overnight/coach-speed-result-2026-12-11.md).

- Unknown hands still contribute public action opportunities. Only entered showdown cards contribute strength samples, including on cache hits.
- 13d kept the completed hand open for retry or deliberate discard. A per-hand `save_id` and an atomic SQLite insert prevent duplicate retries. Identical hands with different IDs remain distinct. Older clients can omit the ID. The 13d retry lived only in memory. 13e persists new retries and cannot reconstruct a request already lost before the upgrade.
- Editing shown cards refreshes net chips from the engine. Unknown showdowns leave stacks unchanged. Profile, history and scoped deletion accept names such as `A/B` through the `name` query parameter. Existing path routes remain available.
- Multiway checks on the river no longer promise another card. A call below break-even explains the existing two-percentage-point tolerance. Recommendations, thresholds and defaults are unchanged.
- [Proposal B](autopilot/reports/step-20.md) was built and failed its adoption tests. Both experimental variants remain off by default. See [development status](DEVELOPMENT.md#project-status-and-how-to-resume-autopilot) and the [autopilot log](autopilot/progress.md).

### 13d verification and open work

- With scratch databases, 22 focused backend tests passed. A two-process retry preserved the original row in a synthetic legacy database. Both launcher cases passed after the frontend build. `pip check` found no broken requirements.
- `npm.cmd run build` and all 21 Node tests passed. Chromium verified keyboard play, undo, a lost save response, retry and discard, edited and removed cards, late responses, manual and automatic saving, unnamed hands and the 360 px layout.
- Full backend `python -m pytest -q -p no:cacheprovider` exited 0 in 15m 14s, including research and machine-exact checks. A separate collection found 1,288 tests. The PowerShell wrapper failed while displaying the summary after pytest exited. Exact pass, skip and warning totals are unavailable. `git diff --check` passed.
- The 13d backend patch applied cleanly to a private archive of 13a at `09ef202`. All 31 combined completion and multiway tests passed, including the existing compatibility hashes. Before integration, review any subsequent 13a changes against `backend/coach/multiway.py` and `backend/main.py` and repeat those checks. Consult `autopilot/overnight/progress-2026-12-12-13a.md` and `multiway-result-2026-12-12.md` in the 13a checkout for the final defaults and timing results.
