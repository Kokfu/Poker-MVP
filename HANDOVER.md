# Poker Coach handover · 12 December 2026

## Ready for review in 13d

`codex/coach-correctness` is an uncommitted checkout based on `d8a16f1`. The baseline includes the [night 12 work log](autopilot/overnight/progress-2026-12-11.md) and [Coach speed results](autopilot/overnight/coach-speed-result-2026-12-11.md). No night 13 work has been merged here.

- Unknown hands still contribute public action opportunities. Only entered showdown cards contribute strength samples, including on cache hits.
- An unconfirmed save keeps the completed hand open for retry or deliberate discard. A per-hand `save_id` and an atomic SQLite insert prevent duplicate retries. Identical hands with different IDs remain distinct. Older clients can omit the ID. The retry request lives in memory until you leave Coach or reload.
- Editing shown cards refreshes net chips from the engine. Unknown showdowns leave stacks unchanged. Profile, history and scoped deletion accept names such as `A/B` through the `name` query parameter. Existing path routes remain available.
- Multiway checks on the river no longer promise another card. A call below break-even explains the existing two-percentage-point tolerance. Recommendations, thresholds and defaults are unchanged.
- [Proposal B](autopilot/reports/step-20.md) was built and failed its adoption tests. Both experimental variants remain off by default. See [development status](DEVELOPMENT.md#project-status-and-how-to-resume-autopilot) and the [autopilot log](autopilot/progress.md).

## Verification and open work

- With scratch databases, 22 focused backend tests passed. A two-process retry preserved the original row in a synthetic legacy database. Both launcher cases passed after the frontend build. `pip check` found no broken requirements.
- `npm.cmd run build` and all 21 Node tests passed. Chromium verified keyboard play, undo, a lost save response, retry and discard, edited and removed cards, late responses, manual and automatic saving, unnamed hands and the 360 px layout.
- Full backend `python -m pytest -q -p no:cacheprovider` exited 0 in 15m 14s, including research and machine-exact checks. A separate collection found 1,288 tests. The PowerShell wrapper failed while displaying the summary after pytest exited. Exact pass, skip and warning totals are unavailable. `git diff --check` passed.
- The 13d backend patch applied cleanly to a private archive of 13a at `09ef202`. All 31 combined completion and multiway tests passed, including the existing compatibility hashes. Before integration, review any subsequent 13a changes against `backend/coach/multiway.py` and `backend/main.py` and repeat those checks. Consult `autopilot/overnight/progress-2026-12-12-13a.md` and `multiway-result-2026-12-12.md` in the 13a checkout for the final defaults and timing results.
