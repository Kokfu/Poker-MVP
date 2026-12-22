# Coach recovery and phone pairing: result (December 22, 2026)

**The held backup and restore work is in, and your own phone gets full use of
the Coach after you pair it once.** Everything is on the branch
`claude/coach-recovery-pairing-157307`. Nothing was merged into main or pushed.
All automated checks pass. The real phone was locked, so that test still needs
doing.

## What you will notice

1. After this is merged, your phone starts as a **guest**: advice and practice
   work, but nothing is saved.
2. On the PC, open Coach at the localhost address, then **Saved data → Pair a
   phone**. A six-digit code appears.
3. On the phone, tap **Pair this device** and type the code. That is the only
   time you need to do it, unless you remove the phone, clear its browser data
   or the PC's Wi-Fi address changes.

The same **Saved data** page lists paired devices with their last use, and
removes one or all of them.

## Who can do what

The server checks this on every request.

| | This PC | Paired phone | Guest |
| --- | --- | --- | --- |
| Advice without a name, 3+ player advice | yes | yes | yes |
| Practice table and 6-max practice | yes, saved | yes, saved | yes, not saved |
| Save hands, named reads, history, review | yes | yes | no |
| Drills and My leaks | yes | yes | no |
| Export, import, backup, restore, every erase | yes | no | no |
| Pair, list and remove devices | yes | no | no |

## What changed

- **Merge.** `codex/coach-data-recovery` is merged in. Only `backend/main.py`
  conflicted, and both sides were kept: multiway settings, the solver options
  and the 6-max practice routes.
- **Codes.** A code works once, lasts five minutes and stops after five wrong
  tries.
- **Tokens.** The phone gets a long random token. The server keeps only a hash
  of it, in a file separate from your hands. So exports and backups contain no
  pairing data, and a restored backup cannot bring a removed phone back.
- **Other websites.** They cannot use the phone's pairing. The Coach never
  trusts an IP address or a forwarded header to recognise a device.
- **Unsaved hands.** If you remove a phone in the middle of a hand, the phone
  says so and keeps the hand. Pair it again to finish or save it. It is saved
  once, never twice.
- **Practice tables.** A table opened by the PC or a paired phone answers only
  to that device. Removing a phone closes its tables, and the hand being played
  there is not saved.
- **New routes.** A new Coach, Drills or practice route with no access level is
  closed to everything except the PC, and a test fails until it gets one.
- Advice, solver behaviour and strategy numbers were not touched.

**One change from today's main:** guests' 6-max hands are no longer stored on
the PC. Hands from the PC and paired phones still are, in their own file. No
page or route can read that file, so no device can see another's hands. Exports,
backups and the erase buttons do not cover it.

## Checks

| Check | Result |
| --- | --- |
| Backend tests, without `machine_exact` | 1,487 passed, 0 failed, 6 skipped, 5 left out as `machine_exact` |
| `coach.reference_spots` | 192 of 192 exact |
| Frontend types, tests and build | passed, 38 of 38 tests |
| Safety checks removed one at a time (5), plus one new route with no level | a test failed each time, as it should |
| Upgrade: main's own code wrote 31 made-up hands, then the new code opened them | every row unchanged |
| Browser, desktop and 360 px | passed, details below |
| OPPO phone | **not tested**, it was on its lock screen |

The six skipped tests need the optional `numba` package, which is not installed
on this PC.

In the browser I ran the real launcher on a scratch database and opened it at
the Wi-Fi address as the "phone". I tried a wrong code, paired, saved a hand,
saw the opponent's read, reloaded, restarted the server, removed the phone
during a hand, confirmed it was a guest again, paired again and saved the kept
hand once. Practice hands, 6-max, Drills and My leaks also worked while paired.
The "Opponent actions (optional)" panel opened at 360 px, fitted the screen and
changed the advice. Neither codes nor tokens appeared in the server log.

That test also found a problem, now fixed: with 3 or more players selected, the
pairing form and kept hands were hidden.

## Not tested

- The real phone, including a phone restart and its own keyboard. In the
  browser, a page reload and a server restart both kept the pairing.
- iPhone or Safari, Docker, and the optional `numba` solver with this branch.
- The five `machine_exact` tests, which the task left out.
- The merge on its own. All results are for the merge and pairing together.
- Three screens at 360 px: resuming a hand, retrying a save, and Drills as a
  guest. They worked, but I only saw them at desktop width.

## Good to know

- **Your home Wi-Fi traffic is not encrypted.** Someone on the same network who
  can watch the traffic could copy a paired phone's token and use it until you
  remove the phone. They could read saved hands and add hands, but not export,
  erase or restore. Pair only on your own Wi-Fi.
- If the PC gets a new Wi-Fi address, the phone must be paired again, and unsaved
  hands stay under the old address. Reserving the PC's address in your router
  avoids this.
- Pairing works only when the phone opens the Coach by IP address, not through a
  named HTTPS address.

## For you to decide

1. **Merge this branch into main?** I suggest running the phone test first:
   unlock the OPPO and repeat the steps at the top.
2. **Is it fine that guests' 6-max hands are not stored?** I chose this to match
   the ordinary practice table. It is one line in `backend/multiway_practice.py`
   if you want them back.
