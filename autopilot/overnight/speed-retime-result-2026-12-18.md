# Speed re-measurement result (December 18, 2026)

Two optional features, timed again because the PC ran about 4 times too slow
on night 13. This is a measurement only. No product code or default changed,
and the night-13 verdicts stay as written. The
[plan](../speed-retime-plan-2026-12-18.md) was written before the timing.

Times are in milliseconds unless marked. "p95" means 95 of 100 requests were
at least this fast.

## Recommendations

| Feature | Recommendation | Main reason |
| --- | --- | --- |
| numba solver | **Keep it optional, off by default** | About 45% faster with identical answers, but the slowest cold answers still miss the 1.0 s target: turn 1,381 ms, river 1,673 ms. |
| Multiway range estimate | **Keep it optional, off by default** | It is now well inside the 1,500 ms limit with 2 and 3 opponents, but with 5 opponents every version still misses its limit. The closest is 32% slower than today's default, and only 10% is allowed. |

numba is worth using if you want faster answers now: start the Coach with
`-FastSolver` after installing `backend/requirements-kernel.txt`.

## Was the PC normal?

Yes for most of the night. The test is the default solver on night 12's own 24
river spots, where night 12's median was 1,505 ms. Up to 1,881 ms counts as
normal.

| When | Median / p95 | Compared with night 12 | Label |
| --- | ---: | ---: | --- |
| 02:23, before everything | 1,994 / 2,971 | 1.32x | somewhat slow |
| 03:26, before multiway | 1,566 / 2,801 | 1.04x | normal |
| 03:52, after multiway | 1,515 / 2,507 | 1.01x | normal |

- The first check passed the quiet test, but other programs then became busy
  (41% total CPU while it ran, against 15–17% in the comparisons). The same
  spots took 2,015 ms in the new environment and 1,764 ms with night 12's code,
  so neither the environment nor the code explains a large difference.
- Both cold passes met the normal-speed rule. The default solver was still
  4–18% slower than on night 12 in pass 1 and 5–30% slower in pass 2.
- After a new card, one check was just outside the rule: the river in pass 1
  had a default median of 290 ms against a limit of 278 ms.
- Every job started after two quiet checks in a row. No pass was repeated or
  left out.

**Why was night 13 slow?** Everything slowed down, not just one feature. The
default solver took 3.9 to 4.5 times as long as on night 12 on the same spots.
Windows' logs rule out battery power and a power-plan change. They also show no
overheating limit, low-memory event, virus scan or update during the timing. One
thing stands out: the
PC had gone to sleep that morning, and the logs never show it returning to its
normal state before it restarted on December 14. That could explain it but is
**not proven**. A restart before important timings is a cheap precaution.

## 1. numba solver

Each cell is median / p95. "Typical gain" is the middle gain over the same
spots. Each pass has 24 spots per street.

### Cold advice (nothing saved beforehand)

| Street | Run | NumPy | numba | Typical gain | numba p95 at most 1,000 |
| --- | --- | ---: | ---: | ---: | --- |
| preflop | night 12 | 62 / 710 | – | – | – |
| preflop | night 13 (slow PC) | 218 / 3,230 | 218 / 1,011 | 26% | no |
| preflop | tonight, pass 1 | 66 / 763 | 67 / 269 | 32% | yes |
| preflop | tonight, pass 2 | 72 / 784 | 76 / 337 | 49% | yes |
| **preflop** | **tonight, pooled** | **66 / 784** | **70 / 305** | **41%** | **yes** |
| flop | night 12 | 832 / 1,347 | – | – | – |
| flop | night 13 (slow PC) | 4,492 / 5,718 | 1,479 / 2,440 | 55% | no |
| flop | tonight, pass 1 | 944 / 1,318 | 461 / 702 | 42% | yes |
| flop | tonight, pass 2 | 1,136 / 1,494 | 500 / 775 | 46% | yes |
| **flop** | **tonight, pooled** | **1,037 / 1,479** | **469 / 775** | **46%** | **yes** |
| turn | night 12 | 1,295 / 2,010 | – | – | – |
| turn | night 13 (slow PC) | 6,189 / 8,301 | 2,434 / 4,247 | 55% | no |
| turn | tonight, pass 1 | 1,407 / 2,143 | 727 / 1,297 | 46% | no |
| turn | tonight, pass 2 | 1,727 / 2,530 | 727 / 1,455 | 45% | no |
| **turn** | **tonight, pooled** | **1,572 / 2,436** | **727 / 1,381** | **45%** | **no** |
| river | night 12 | 1,505 / 2,223 | – | – | – |
| river | night 13 (slow PC) | 6,656 / 10,774 | 2,334 / 5,258 | 56% | no |
| river | tonight, pass 1 | 1,679 / 2,595 | 750 / 1,523 | 46% | no |
| river | tonight, pass 2 | 1,716 / 3,155 | 819 / 1,692 | 46% | no |
| **river** | **tonight, pooled** | **1,712 / 2,885** | **761 / 1,673** | **46%** | **no** |

### After a new card

| Street | Run | NumPy | numba | Typical gain | numba p95 at most 1,000 |
| --- | --- | ---: | ---: | ---: | --- |
| turn | night 12 | 557 / 891 | – | – | – |
| turn | night 13 (slow PC) | 2,064 / 3,176 | 1,163 / 2,045 | 32% | no |
| turn | tonight, pass 1 | 642 / 933 | 409 / 689 | 28% | yes |
| turn | tonight, pass 2 | 590 / 998 | 412 / 698 | 21% | yes |
| **turn** | **tonight, pooled** | **618 / 998** | **409 / 698** | **26%** | **yes** |
| river | night 12 | 223 / 646 | – | – | – |
| river | night 13 (slow PC) | 835 / 2,631 | 390 / 1,312 | 51% | no |
| river | tonight, pass 1 | 290 / 743 | 154 / 525 | 44% | yes |
| river | tonight, pass 2 | 244 / 733 | 136 / 404 | 45% | yes |
| **river** | **tonight, pooled** | **265 / 743** | **141 / 478** | **45%** | **yes** |

**Against the limit.** Four of the six targets are met: cold preflop and flop,
and both streets after a new card. Cold turn and cold river are missed. Of 48
cold requests each, 12 on the turn and 17 on the river took over 1 second with
numba, against 32 and 31 without it.

**Is tonight's PC to blame for the misses?** No. Scaling the numba p95 to
night 12's speed would still give about 1,140 ms on the turn and 1,289 ms on the
river. This is an estimate, not a measurement.

**Was night 13's gain exaggerated?** Yes, somewhat. It showed about 55% on the
cold flop, turn and river. Tonight it was 45–46%.

**Was numba really on?** Yes. All 48 test processes had the solver they were
asked for, at the start and at the end. In a separate count, all 6,900 solver
rounds used the compiled code. All 384 cold answers matched the saved
fingerprints, and all answers after a new card matched between the two solvers.
With numba off, the reference check gave 192 of 192 exact matches.

### Start-up

Seconds, middle value of three rounds.

| Mode | Launch to ready | First answer takes | Launch to first answer | Each round | Server start-up work | Night 13, launch to first answer |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| NumPy | 4.4 | 5.0 | 9.3 | 13.4 / 9.3 / 9.0 | 0.0 | 43.4 |
| numba, first ever start | 11.2 | 1.3 | 12.5 | 12.7 / 12.3 / 12.5 | 6.5 | 39.9 |
| numba, later starts | 5.5 | 1.2 | 6.9 | 6.5 / 6.9 / 7.0 | 1.0 | 19.7 |

The very first start with numba is about 3 seconds slower to the first answer,
because the code is compiled once. After that the Coach is ready about 1 second
later than with NumPy, but the first answer arrives about 2.4 seconds sooner.
Start-up is not a reason to leave numba off.

### What to speed up first

The solver's repeated rounds took about 81% of request time on the river and 68%
on the turn in tonight's 24-spot count. Night 13's profile split the work
further: the payoff calculations at the end of each line were the largest part
(34% turn, 37% river), then comparing hands (32% and 29%).

Start with the **payoff calculations**, by reusing their memory between rounds.
That alone will not be enough: p95 must fall by another 28% on the turn and 40%
on the river, so the hand comparisons need work too.

## 2. Multiway range estimate

A is today's default. B uses the opponents' entered actions, C assumes a likely
range, and D does both. Each cell is median / p95. Each pass has 32 typical
requests per opponent count, and the arm order changed every pass. There is no
night-12 measurement of these arms.

### Typical hands

| Arm | Opponents | Night 13 (slow PC) | Pass 1 | Pass 2 | Pass 3 | Pass 4 | Pooled tonight | Limit (p95) | Result |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| A | 2 | 614 / 832 | 183 / 239 | 180 / 226 | 176 / 248 | 172 / 235 | **177 / 238** | – | baseline |
| A | 3 | 731 / 848 | 238 / 298 | 229 / 284 | 233 / 304 | 234 / 272 | **233 / 298** | – | baseline |
| A | 5 | 1,050 / 1,146 | 324 / 407 | 317 / 413 | 332 / 419 | 301 / 355 | **318 / 407** | – | baseline |
| B | 2 | 1,079 / 1,469 | 367 / 476 | 379 / 468 | 385 / 523 | 351 / 459 | **371 / 487** | 1,500 | pass |
| B | 3 | 1,322 / 1,863 | 434 / 613 | 436 / 576 | 446 / 602 | 428 / 603 | **436 / 601** | 1,500 | pass |
| B | 5 | 1,791 / 2,110 | 614 / 700 | 630 / 749 | 623 / 765 | 615 / 745 | **619 / 745** | 447 | **fail** |
| C | 2 | 558 / 902 | 228 / 325 | 243 / 382 | 227 / 323 | 207 / 310 | **222 / 327** | 1,500 | pass |
| C | 3 | 929 / 1,109 | 286 / 364 | 293 / 381 | 288 / 370 | 275 / 340 | **286 / 366** | 1,500 | pass |
| C | 5 | 1,355 / 1,683 | 412 / 536 | 429 / 527 | 400 / 536 | 385 / 540 | **412 / 536** | 447 | **fail** |
| D | 2 | 1,126 / 1,381 | 348 / 499 | 351 / 488 | 333 / 492 | 368 / 469 | **349 / 488** | 1,500 | pass |
| D | 3 | 1,323 / 1,734 | 442 / 572 | 414 / 525 | 412 / 518 | 425 / 536 | **432 / 547** | 1,500 | pass |
| D | 5 | 1,813 / 2,023 | 606 / 697 | 608 / 708 | 588 / 656 | 613 / 690 | **604 / 691** | 447 | **fail** |

The 5-opponent limit is A's pooled p95 of 407 ms plus 10%, which is 447 ms.

- **2 and 3 opponents: pass.** Every arm passed in every single pass. Night 13's
  failures here (B 1,863 ms, D 1,734 ms) were the slow PC.
  A [November test](coach-latency.md) of B also passed (565 ms with 2, 804 ms with 3).
- **5 opponents: fail.** Tonight B, C and D were 1.83, 1.32 and 1.70 times A.
  On night 13 they were 1.84, 1.47 and 1.77 times A. Both arms ran on the same
  PC each night, so the slow PC does not explain this failure. All three failed
  in every pass.

No arm passes all the registered limits, so the rule says to leave the default
alone.

### Longest hands (32 actions, for information only)

| Arm | Opponents | Night 13 (slow PC) | Pass 1 | Pass 2 | Pass 3 | Pass 4 | Pooled tonight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| A | 2 | 208 / 288 | 63 / 93 | 55 / 89 | 62 / 77 | 52 / 89 | **58 / 89** |
| A | 3 | 275 / 310 | 78 / 115 | 94 / 123 | 80 / 115 | 75 / 98 | **80 / 115** |
| A | 5 | 362 / 378 | 109 / 145 | 124 / 156 | 104 / 130 | 102 / 138 | **110 / 144** |
| B | 2 | 1,190 / 1,872 | 418 / 537 | 421 / 499 | 436 / 508 | 430 / 544 | **427 / 505** |
| B | 3 | 1,527 / 2,117 | 502 / 711 | 491 / 670 | 512 / 748 | 540 / 729 | **515 / 702** |
| B | 5 | 1,610 / 5,908 | 542 / 2,126 | 549 / 1,952 | 597 / 2,047 | 548 / 2,120 | **554 / 1,952** |
| C | 2 | 216 / 282 | 60 / 78 | 60 / 69 | 54 / 77 | 58 / 94 | **58 / 77** |
| C | 3 | 279 / 347 | 89 / 119 | 87 / 116 | 89 / 124 | 92 / 135 | **89 / 119** |
| C | 5 | 554 / 619 | 186 / 218 | 183 / 244 | 186 / 220 | 175 / 205 | **181 / 212** |
| D | 2 | 1,221 / 1,682 | 412 / 532 | 421 / 469 | 412 / 493 | 413 / 482 | **413 / 469** |
| D | 3 | 1,356 / 1,921 | 496 / 708 | 492 / 747 | 454 / 649 | 488 / 688 | **483 / 686** |
| D | 5 | 1,341 / 4,202 | 522 / 1,600 | 512 / 1,658 | 480 / 1,674 | 500 / 1,719 | **506 / 1,600** |

Each pass has 16 requests per opponent count. With 5 opponents, B and D still
have occasional answers of about 1.6 to 2.1 seconds.

### What to speed up first

A short profile, added after the timing and not in the plan, shows two causes
with 5 opponents in arm D:

- building each opponent's range: about 35% of the time (45% in the longest
  hands). The default does none of this.
- dealing random hands that fit those ranges: about 39% (52% in the longest
  hands).

Start with the **range building**, since it is pure extra work. D's p95 must
fall from 691 to 447 ms, or 35%, so it would probably need the dealing step too.

### A choice for the owner

With 5 opponents D costs about 0.3 seconds more at p95 and is still well under
1.5 seconds on typical hands. Night 13 found that it cut the average cost of
fold-or-continue mistakes by 24% against computer-made opponents. You may decide that this is worth it. If so,
write down a new 5-opponent limit first, then time D again. Changing the limit
to fit tonight's numbers would not be a fair test. I would include 4 and 6
opponents, which these tests do not time, and decide whether 2-second answers on
very long hands are acceptable.

## How far to trust this

- **Solid:** the size of the numba gain, the missed river target, the identical
  answers, and the multiway passes and failures. Each showed up in every pass.
- **Less solid:** exact p95 values. They rest on a few slow requests: 48 per
  street for the solver and 128 per opponent count for typical multiway hands.
- One PC and one night were tested, with a fixed set of test spots.
- All timings use one math thread so that answers can be compared exactly. The
  normal launcher does not set this, so everyday speed can differ.
- Multiway times exclude the browser and network.
- The numba profile shares are from night 13's slow PC, and profiling itself
  changes the timings. Treat all shares as rough.
- Before timing, I tested the multiway script on the first ten requests of arm
  D. My own wrapper had a fault, which I fixed before any real run. Those test
  times are not used.

## Evidence

Night 12: [cold](jobs/dec11-e12-cold-paired.json),
[after a new card](jobs/dec11-e12-street-change.json).
Night 13: [numba result](kernel-result-2026-12-12.md),
[multiway result](multiway-result-2026-12-12.md),
[profile](jobs/dec12-13b-profile.json).

Tonight:

- [PC checks and job log](jobs/dec18-retime-host.json)
- [cold advice](jobs/dec18-retime-cold.json)
- [after a new card](jobs/dec18-retime-street-change.json)
- [start-up](jobs/dec18-retime-startup.json)
- [multiway, including the profile](jobs/dec18-retime-multiway.json)
- [reference check and numba use](jobs/dec18-retime-checks.json)
