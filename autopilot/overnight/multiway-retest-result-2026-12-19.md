# Multiway range estimate: speed re-test result (December 19, 2026)

This re-tests the speed of the optional multiway range estimate against the
owner's new limit. It is a measurement only. No product code or default
changed, and nothing was turned on. The [limit](../prereg-multiway-latency-2026-12-19.md)
and the [plan](../multiway-retest-plan-2026-12-19.md) were written before the
timing.

The four arms:

- **A** is today's default.
- **B** uses the opponent actions you enter (`POKER_COACH_MULTIWAY_RANGES=1`).
- **C** assumes a likely range (`POKER_COACH_MULTIWAY_IMPLICIT=1`).
- **D** does both.

Times are in milliseconds. "p95" means 95 of 100 requests were at least this
fast. "Pooled" means all four passes together.

## Result

| Arm | Verdict | Highest pooled p95 (2–6 opponents) | Highest single-pass p95 |
| --- | --- | ---: | ---: |
| D | **pass** | 571 (6 opponents) | 617 |
| B | **pass** | 1,002 (6 opponents) | 1,044 |
| C | **pass** | 433 (6 opponents) | 454 |

All three arms meet the limit: a pooled p95 of at most 1,500 ms with 2, 3, 4,
5 and 6 opponents. No pass was over 1,500 ms, so none is a borderline pass. No
typical request in any arm took more than 1.1 s. The slowest was 1,047 ms, in
B.

**Recommendation: D.** It is first in the registered order (D, then B, then
C) and it passes with room to spare. This is for you to decide. Nothing has
been turned on. What turning it on would involve is listed
[below](#if-you-decide-to-turn-d-on).

The limit was chosen after seeing the December 18 numbers. The test is still
fair because every request was timed again, and 4 and 6 opponents had never
been timed before. The original registration and its verdicts stay as
written.

## Was the PC quiet and at normal speed?

Yes. Every job started after two quiet checks in a row, five minutes apart.
Both speed checks were normal, and faster than night 12.

| When | Check | Result |
| --- | --- | --- |
| 01:51–02:06 | quiet check before the first speed check | 4 checks. The 01:56 check failed with 949 MB free. The 02:01 and 02:06 checks passed (CPU 24.0% and 16.1%, 1,167 and 1,475 MB free) |
| 02:06 | speed check before | median 966 / p95 1,685, **0.64x night 12: normal** |
| 02:07–02:12 | quiet check before multiway | passed first time (CPU 19.2% and 12.7%, 1,653 and 1,740 MB free) |
| 02:12–02:30 | multiway job, 32 processes | all finished without error. Average CPU 26.8% (peak 51.7%), lowest free memory 944 MB |
| 02:30–02:35 | quiet check before the last speed check | passed first time (CPU 7.4% and 13.4%, 2,609 and 2,013 MB free) |
| 02:35 | speed check after | median 889 / p95 1,657, **0.59x night 12: normal** |

"Normal" means a median of at most 1,881 ms, which is 1.25 times night 12's
1,505 ms. All 48 speed-check answers matched their saved fingerprints.

Two things to know:

- **The PC was about 40% faster than on December 18.** The code is the same,
  and both speed checks agree (0.59–0.64x night 12, against 1.01–1.04x on
  December 18). The default arm A was also 0.57–0.61 times its December 18
  time. The cause is not known. The PC has not restarted since December 14,
  and the clock speed was about the same as on December 18 (160% of base
  against 156%). Faster than night 12 counts as normal under the rules, but
  it makes every number below look better than on an average evening. See
  [How far to trust this](#how-far-to-trust-this).
- **Other programs were busier at the start of the job.** One test process
  uses about 8% of this 12-thread PC. At 02:13:27, during B's pass 1, total
  CPU was 34% and free memory had dropped to 944 MB. B's pass 1 is
  clearly slower than its other passes from 3 opponents up (6 opponents:
  p95 1,044 against 562–614). Under the no-second-tries rule it stays in the
  results. It raises B's pooled p95 but does not change any verdict.

## Typical hands

Each cell is median / p95. Each pass has 32 requests per opponent count, so
each pooled value covers 128. December 18 timed only 2, 3 and 5 opponents.

| Arm | Opponents | Dec 18 pooled | Pass 1 | Pass 2 | Pass 3 | Pass 4 | **Pooled tonight** | p95 at most 1,500 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 2 | 177 / 238 | 115 / 141 | 120 / 157 | 110 / 139 | 111 / 135 | **115 / 143** | baseline |
| A | 3 | 233 / 298 | 148 / 185 | 151 / 204 | 141 / 160 | 140 / 163 | **145 / 170** | baseline |
| A | 4 | not timed | 177 / 199 | 180 / 213 | 170 / 194 | 168 / 201 | **176 / 201** | baseline |
| A | 5 | 318 / 407 | 212 / 270 | 213 / 253 | 194 / 224 | 198 / 223 | **205 / 246** | baseline |
| A | 6 | not timed | 242 / 292 | 239 / 317 | 225 / 252 | 229 / 266 | **234 / 283** | baseline |
| B | 2 | 371 / 487 | 248 / 320 | 230 / 302 | 222 / 289 | 221 / 300 | **228 / 304** | yes |
| B | 3 | 436 / 601 | 334 / 738 | 278 / 386 | 259 / 353 | 273 / 372 | **279 / 562** | yes |
| B | 4 | not timed | 547 / 646 | 321 / 376 | 305 / 365 | 304 / 385 | **324 / 621** | yes |
| B | 5 | 619 / 745 | 459 / 904 | 416 / 501 | 379 / 418 | 385 / 459 | **407 / 704** | yes |
| B | 6 | not timed | 896 / 1,044 | 533 / 614 | 490 / 562 | 503 / 570 | **520 / 1,002** | yes |
| C | 2 | 222 / 327 | 153 / 194 | 157 / 181 | 148 / 178 | 144 / 171 | **152 / 178** | yes |
| C | 3 | 286 / 366 | 182 / 219 | 186 / 217 | 189 / 223 | 177 / 230 | **186 / 219** | yes |
| C | 4 | not timed | 225 / 276 | 225 / 264 | 230 / 273 | 217 / 265 | **226 / 265** | yes |
| C | 5 | 412 / 536 | 271 / 321 | 295 / 339 | 282 / 326 | 278 / 325 | **287 / 333** | yes |
| C | 6 | not timed | 333 / 429 | 331 / 454 | 329 / 410 | 330 / 433 | **330 / 433** | yes |
| D | 2 | 349 / 488 | 227 / 296 | 228 / 442 | 222 / 287 | 215 / 283 | **223 / 299** | yes |
| D | 3 | 432 / 547 | 281 / 352 | 272 / 368 | 269 / 375 | 264 / 336 | **271 / 352** | yes |
| D | 4 | not timed | 307 / 376 | 307 / 366 | 304 / 355 | 294 / 338 | **303 / 365** | yes |
| D | 5 | 604 / 691 | 395 / 435 | 398 / 468 | 383 / 432 | 369 / 443 | **386 / 441** | yes |
| D | 6 | not timed | 507 / 617 | 502 / 574 | 486 / 543 | 472 / 523 | **495 / 571** | yes |

- **D** stayed between 283 and 617 ms at p95 in every single pass, at every
  opponent count. With 5 opponents it took 441 ms, against 691 ms on
  December 18. The default took 246 ms against 407 ms, so most of the drop
  comes from the faster PC.
- **B** is the slowest arm. Without its disturbed pass 1, its 6-opponent p95
  would be 607 ms instead of 1,002 ms. That figure is for information only.
- **C** is the fastest of the three. It costs at most about 150 ms more than
  the default at p95.

## Longest hands (32 actions, for information only)

There is no limit here, as before. Each pass has 16 requests per opponent
count, so each pooled value covers 64. "Over 1.5 s" and "Over 2 s" count
answered requests.

| Arm | Opponents | Dec 18 pooled | Pass 1 | Pass 2 | Pass 3 | Pass 4 | **Pooled tonight** | Over 1.5 s | Over 2 s | Slowest |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 58 / 89 | 44 / 67 | 47 / 96 | 42 / 52 | 43 / 48 | **44 / 61** | 0 of 64 | 0 of 64 | 96 |
| A | 3 | 80 / 115 | 52 / 59 | 52 / 65 | 51 / 59 | 50 / 65 | **51 / 59** | 0 of 64 | 0 of 64 | 65 |
| A | 4 | not timed | 60 / 70 | 62 / 90 | 58 / 61 | 59 / 70 | **60 / 70** | 0 of 64 | 0 of 64 | 90 |
| A | 5 | 110 / 144 | 68 / 80 | 70 / 75 | 66 / 94 | 67 / 79 | **68 / 79** | 0 of 64 | 0 of 64 | 94 |
| A | 6 | not timed | 81 / 107 | 77 / 86 | 75 / 83 | 76 / 105 | **77 / 97** | 0 of 64 | 0 of 64 | 107 |
| B | 2 | 427 / 505 | 306 / 398 | 274 / 351 | 259 / 341 | 267 / 372 | **273 / 341** | 0 of 64 | 0 of 64 | 398 |
| B | 3 | 515 / 702 | 354 / 474 | 325 / 457 | 332 / 486 | 313 / 449 | **329 / 457** | 0 of 64 | 0 of 64 | 486 |
| B | 4 | not timed | 330 / 762 | 315 / 771 | 290 / 750 | 283 / 763 | **300 / 750** | 0 of 64 | 0 of 64 | 771 |
| B | 5 | 554 / 1,952 | 362 / 1,360 | 339 / 1,360 | 366 / 1,252 | 322 / 1,277 | **348 / 1,252** | 0 of 64 | 0 of 64 | 1,360 |
| B | 6 | not timed | 488 / 2,313 | 465 / 2,176 | 455 / 2,122 | 443 / 2,183 | **453 / 2,122** | 4 of 60 (+4 refused) | 4 of 60 | 2,313 |
| C | 2 | 58 / 77 | 39 / 58 | 48 / 74 | 40 / 58 | 40 / 60 | **40 / 58** | 0 of 64 | 0 of 64 | 74 |
| C | 3 | 89 / 119 | 54 / 74 | 65 / 96 | 55 / 78 | 54 / 80 | **56 / 81** | 0 of 64 | 0 of 64 | 96 |
| C | 4 | not timed | 77 / 103 | 82 / 110 | 76 / 93 | 77 / 122 | **78 / 95** | 0 of 64 | 0 of 64 | 122 |
| C | 5 | 181 / 212 | 116 / 132 | 138 / 191 | 118 / 139 | 114 / 133 | **118 / 154** | 0 of 64 | 0 of 64 | 191 |
| C | 6 | not timed | 188 / 204 | 201 / 252 | 185 / 204 | 180 / 200 | **188 / 209** | 0 of 64 | 0 of 64 | 252 |
| D | 2 | 413 / 469 | 278 / 343 | 273 / 344 | 250 / 315 | 258 / 326 | **264 / 315** | 0 of 64 | 0 of 64 | 344 |
| D | 3 | 483 / 686 | 317 / 433 | 312 / 431 | 301 / 406 | 306 / 431 | **306 / 414** | 0 of 64 | 0 of 64 | 433 |
| D | 4 | not timed | 268 / 681 | 272 / 662 | 248 / 607 | 254 / 629 | **265 / 607** | 0 of 64 | 0 of 64 | 681 |
| D | 5 | 506 / 1,600 | 322 / 1,093 | 346 / 1,087 | 289 / 1,041 | 307 / 1,088 | **327 / 1,041** | 0 of 64 | 0 of 64 | 1,093 |
| D | 6 | not timed | 432 / 2,263 | 428 / 2,188 | 419 / 2,148 | 401 / 2,215 | **417 / 2,156** | 8 of 64 | 8 of 64 | 2,263 |

In plain numbers:

- **A and C:** no long-history request took over 1.5 s. The slowest was
  252 ms.
- **D:** 8 of 320 long requests took over 1.5 s, and all 8 also took over
  2 s (2,093–2,263 ms). All 8 had 6 opponents. They were the same two test
  hands in every pass, both with every action a pot-sized raise. With 5
  opponents nothing took over 1.5 s (slowest 1,093 ms). On December 18, on a
  slower PC, its 5-opponent p95 was 1.6–1.7 s in every pass.
- **B:** 4 of 316 answered long requests took over 1.5 s, and all 4 also took
  over 2 s (2,122–2,313 ms), all with 6 opponents. One more 6-opponent hand
  was **refused** in every pass, after 2.3–2.5 s. The error was "the supplied
  opponent ranges overlap too heavily to estimate equity". That is 8 of 320
  long requests over 2 s if the refusals are counted. D answered the same
  hand in about 2.1 s.

These are extreme test histories. Nobody is likely to enter 32 raises by
hand, but someone could.

## If you decide to turn D on

Turning on D would involve:

1. **The settings.** Make `POKER_COACH_MULTIWAY_RANGES` and
   `POKER_COACH_MULTIWAY_IMPLICIT` on by default, with `=0` turning either
   off, as the original registration says. They are read in
   `ranges_enabled()` and `implicit_enabled()` in `backend/coach/multiway.py`.
2. **The advice note text** in `backend/coach/multiway.py`. Each note must
   say what the estimate now assumes. With D on, the note after the flop
   already says it "starts from hands that could have called preflop".
   Check the default note, which mentions random hands, and the
   recorded-actions note, which says unrecorded opponents have uniform
   ranges. Each must still be true in every case where it can appear, for
   example preflop, where the likely range is not used. Check the matching
   intro sentence in `frontend/src/CoachMultiway.tsx` too.
3. **The "Opponent actions" panel.** Today it shows fully open whenever the
   setting is on. With D on by default, it would appear for everyone. Make it
   collapsed until opened, so entering actions stays optional, and usable on
   a 360-pixel-wide phone screen. Then run the frontend checks and update
   the README paragraphs in plain words.
4. **The standard regression check** before calling the change done.

**Remember:** night 13's accuracy gain (D cut the average cost of
fold-or-continue mistakes by about 24%) was measured against simulated
opponents with made-up playing styles. Real players may differ. Tonight
shows only that D is fast enough.

## How far to trust this

- **Solid:** every arm passed in every pass at every opponent count, mostly
  by a wide margin. D's worst single pass was 617 ms against a limit of
  1,500.
- **Tonight's PC was unusually fast.** A rough estimate puts D at about
  950 ms at p95 with 6 opponents at December 18's speed, still under the
  limit. B would be about 1,660 ms, over it, though much of that comes from
  its disturbed pass 1. Both figures scale tonight's numbers by how much
  faster arm A was than on December 18 (1.66 times). They are estimates,
  not measurements. On a PC as slow as night 13's, none of this would hold.
- **6 opponents were the slowest tested.** The Coach also offers 7 and 8
  opponents, which were not timed.
- **Long histories with 6 opponents** take 2–2.3 s in B and D. At
  December 18's speed that would be roughly 3.5 s (estimate).
- **The 4- and 6-opponent requests are built from the 3-opponent test
  hands,** in the same way as the 5-opponent ones. They are synthetic
  histories, not real play.
- One PC, one night, one math thread (as on December 18, so that answers are
  repeatable). The normal launcher does not set one thread, so everyday
  speed can differ. Times exclude the browser and network.
- Before timing, a short untimed smoke run checked the new requests. Its
  times are not used.

## Evidence

- [Limit](../prereg-multiway-latency-2026-12-19.md) and
  [plan](../multiway-retest-plan-2026-12-19.md), including the smoke run and
  the frozen file hashes
- Driver: [dec19-multiway-timing.py](jobs/dec19-multiway-timing.py)
  (SHA-256 `fe718cf9…31db0e`)
- [PC checks, speed checks and job log](jobs/dec19-multiway-host.json)
- [All multiway timings, verdicts, long-history counts, refusals and the
  derived estimates](jobs/dec19-multiway-timing.json). December 18 values come
  from [dec18-retime-multiway.json](jobs/dec18-retime-multiway.json).
- Raw per-request times, logs and counters are in this session's scratch
  folder. They are not in the repository.
