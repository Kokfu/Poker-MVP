# Security and privacy boundaries

Poker Analyzer MVP is local educational software. These controls define its scope; they are not a claim that the project is production-grade security software.

## Explicit exclusions

The application does not:

- place or assist with real-money actions;
- integrate with external poker sites;
- automate a browser against a poker platform;
- click poker controls automatically;
- use OCR, screen scraping, or screenshot card extraction;
- access opponent hidden cards;
- expose future board cards;
- expose deck order, remaining deck contents, burn cards, or RNG state;
- provide an AI-training pipeline in Phase 2.

Browser verification is limited to the local application.

## Information boundary

The simulation engine owns hole cards, future cards, deck order, and RNG state. A bot receives only its engine-authoritative `Observation`: its own cards, the public board, visible stacks and commitments, legal actions, and target bounds.

Internal hand-history schema 1.0 follows the same boundary. Action, blind, street, board, runout, and settlement events contain only the public board available at that event. They never contain opponent hole cards, future board cards, deck order, remaining-deck contents, burn cards, or RNG state. At a normal showdown only, the showdown event may contain both legitimately revealed hole-card pairs. A fold-ended history reveals neither player's private cards.

The history validator rejects hole-card disclosure outside showdown, disclosure in fold-ended histories, invalid board progression, duplicate public or revealed cards, and final-state inconsistencies.

Phase 3C1 `DecisionObservation` has the same stricter per-decision boundary: `DecisionState` serializes only hero hole cards and cards public at that decision. It contains no opponent-hole-card, future-board, deck, deck-order, remaining-deck, burn-card, or RNG fields. Its builder is deterministic and read-only; tests recursively inspect serialized observations and verify construction does not change deck order or later deterministic play.

Phase 3B2 exposes histories only through dedicated history API routes and CLI commands. The public serializer validates each typed history before serialization and recursively rejects deck, future-card, remaining-deck, and burn-card keys. Existing Analyzer, Simulator, Match, frontend, and dataset responses do not gain histories or hole cards.

History exports are explicit local UTF-8 JSON files. Existing files require `--overwrite`; there is no automatic export, server-side history database, history lookup endpoint, upload, or external transmission.

Dataset schema 2.0 rejects privacy-leaking keys anywhere in a record, including:

- `opponent_cards`
- `opponent_hole_cards`
- `villain_cards`
- `future_cards`
- `deck`
- `deck_order`
- `remaining_deck`
- `burn_cards`

The validator also rejects unknown fields, malformed values, unsupported schema versions, cross-record terminal inconsistencies, and more than one simulation ID in a file.

## Input and runtime safeguards

Phase 3C2 opponent profiles use only public completed-history actions, stacks, commitments, pot, and street. The persistent match supplies a snapshot before the current action and updates after settlement, so no current/future action, hidden card, future board, deck, or RNG can leak into it. Profile serialization contains only finite aggregate statistics.

Phase 3C4 `adaptive` receives that same immutable pre-decision snapshot only. Its exploit engine receives `DecisionObservation`, the Expert baseline action/explanation, and no engine reference. Therefore decision N cannot incorporate its own action, later actions in its hand, future hands, board cards not yet public, unrevealed hole cards, or deck state. Its explanation serializes only public statistic aggregates and action metadata.

## Range-inference boundary

Phase 3D2 range inference accepts only Hero cards, the currently public board, earlier public actions, and an optional earlier public profile snapshot. It has no engine/deck input and never reads opponent actual cards, burn cards, remaining deck, deck order, future board, or future/current action. Candidate combos are hypotheses. Legitimately revealed showdown cards are allowed only in separate post-hand calibration and never alter a decision-time range.

`PublicRangeTracker` requires callers to provide actions sequentially with the board visible at that action, preventing an implicit retrospective board lookup. Range-equity sampling creates a dedicated local RNG; it does not save, restore, or consume engine, deck, bot, match, or evaluation RNG state.

- FastAPI/Pydantic validates card notation, card uniqueness, board length, opponent count, numeric bounds, bot names, stack bounds, and EquityBot iteration choices.
- The simulation API is capped at 10,000 hands per request.
- Engine-authoritative legal actions and targets prevent built-in bots from bypassing betting rules.
- A malformed custom-bot fallback uses Check when legal and Fold otherwise, preserving state safety while recording an illegal-action diagnostic.
- Settlement asserts total-chip conservation.
- Hand-history validation checks per-event chip conservation, non-negative stacks and pots, connected before/after snapshots, privacy, and final cleanup.
- Docker Compose binds backend and frontend ports to `127.0.0.1`.
- CORS permits only configured local frontend origins.

The application has no credential store or external-site secrets. Explicitly generated dataset and benchmark files remain on the user's local filesystem and should be handled according to the user's own privacy requirements.

## Single-hand Replay

`Replay` renders locally generated single-hand and persistent-match histories. The shared event renderer uses only the selected event's public board and fields, so changing hands or moving earlier cannot retain future board cards. Folded hole cards remain hidden; showdown cards may appear only in the legitimate showdown event.

## Phase 3C3 strategy boundary

ExpertRuleBot consumes only the existing `DecisionObservation` privacy boundary. Its profile adjustment uses only optional public completed-hand aggregates, is disabled for very-low/low confidence samples, and never predicts hidden cards. Its decision path consumes neither deck nor bot RNG.

## Evaluation boundary

Phase 3D1 evaluation consumes settled results but does not expand a bot's information boundary. It validates the existing privacy-safe history for every evaluated hand and exports performance values, configuration, seeds, orientations, and adaptive aggregate diagnostics—not deck order, RNG state, future cards, or folded private cards. Evaluation report schema 1.0 is independent of history schema 1.0 and dataset schema 2.0.

Schedule generation, aggregation, confidence intervals, interpretation, and JSON formatting never receive the poker engine's RNG. Bootstrap resampling uses a separately seeded local statistics RNG. JSON files are created only at caller-supplied paths, are UTF-8, and refuse overwrite by default. There is no evaluation API, database, automatic repository artifact, external transmission, or live-poker integration.

# Range strategy privacy boundary

Range-aware strategy inputs are public action history to the current decision, Hero hole cards, public board cards, and optional completed-hand profile data.  Candidate opponent combinations are explicitly hypotheses, not hidden-card reads.  Showdown calibration remains post-hand diagnostic work and is not strategy input.

## Phase 5 boundaries

**Solver bots.** `solver` and `solver_adaptive` read only their
`DecisionObservation`: their own cards, the public board, public actions, and
the public `OpponentModel` snapshot.  Ranges are public beliefs over all
combos; a test asserts the solver module never references engine internals,
the deck, or revealed opponent cards.  Mixed-strategy sampling uses a private
SHA-256-seeded RNG.

**Coach.** Manual entries and completed host and paired practice hands share a local SQLite file at
`backend/data/coach.sqlite` by default. `COACH_DB_PATH` overrides the path, and
Compose uses a named volume. Rows contain the player's own cards, public board and
actions, and any opponent cards legitimately revealed at showdown. The app keeps
these rows local. The optional multiway feature accepts the player's own cards,
the public board and per-seat public actions in street order. It derives candidate
cards from this evidence.

**Practice tables.** Each browser seat uses an opaque capability sent in the
`Authorization` header. The browser holds it in session storage and the server
keeps it in memory for the life of the table. Table responses contain that seat's
own cards and public state. A legitimate showdown can reveal the other seat's
cards. Seeds and replay state remain server-side. The server validates bodies,
actions, revisions and deadlines, and limits creation and per-seat requests.
The Windows launcher serves the built frontend files and the existing API from
one process. It keeps the separate API port on loopback and exposes the web
port on the selected Private interface. With a Public or unknown network at
startup, the web port stays on loopback. The LAN listener serves assets from
`frontend/dist`. The backend uses each client's socket address for practice
table creation limits. Guests get session-only tables, anonymous advice and
public settings. A table opened by the host or a paired device answers only to
that same device, even if another one has its key. A guest table has no owner
to check, so its key is its only protection.

**6-max practice.** `/api/practice/multiway` follows the same rules. Completed
host and paired hands go to a separate file (`coach.multiway.sqlite`) under a
random table ID, with no device name. Guest hands are not stored. No route
reads that file, so no device can list another's hands. Coach exports, backups
and erase controls do not cover it. Delete the file to erase it.

**Access levels.** The server gives every request one of three levels before it
reads the body. `backend/coach/access.py` lists the level of each Coach, Drills
and practice route. A route missing from that list is host-only, and a test
fails until it is added.

| | Host computer | Paired device | Guest |
| --- | --- | --- | --- |
| Anonymous advice, 3+ player advice | yes | yes | yes |
| Practice tables, 6-max practice | yes, saved | yes, saved | yes, not saved |
| Save hands, named reads, history, review | yes | yes | no |
| Drills and My leaks | yes | yes | no |
| Export, import, backup, restore, every erase | yes | no | no |
| Database and backup location | yes | no | no |
| Pair, list and remove devices | yes | no | no |

- **Host** is a program on this computer that connects over loopback, with a
  loopback Host and a matching Origin if one is sent. There is no login, so
  any local user or program has this access.
- **Paired** is a device that sends a token it got by entering a one-time code.
- **Guest** is everything else. An IP address or a forwarded header never
  raises the level. A forwarded or guest-marked request is never the host.

**Pairing.** The host shows a random six-digit code. It works once, lasts five
minutes, is replaced by the next code, and stops after five wrong tries. It is
kept only in memory. The device receives a random 256-bit token. The server
stores its SHA-256 hash, never the token, in `coach.devices.sqlite`, with the
device name and when it was paired and last used. For the default database that
file is in `%LOCALAPPDATA%\PokerCoach`, outside the synced project folder. For
another `COACH_DB_PATH` it sits beside that database.

- The token travels in the `X-Coach-Device` header. It is never in a URL or a
  cookie, and the server log records neither the token nor the code.
- Another website cannot send that header, cannot read the browser storage the
  token is in, and gets no CORS permission. The server also refuses a paired
  request or a code whose Host is a name instead of an IP address (this stops
  DNS rebinding), whose Origin differs from the Host, or that writes without an
  Origin. A paired device therefore has to open Coach by IP address.
- Removal is checked on every request, so it applies to the next one. It also
  closes the device's open practice tables.
- Exports contain hands only, and pairing data is not in the Coach database, so
  no backup holds it and no restore brings a removed device back.

**What pairing does not protect against.** Coach uses plain HTTP on the home
network, so nothing is encrypted. **Someone on the same network who can watch
the traffic could copy a paired device's token and use it until you remove the
device.** They could also read the code while it is entered, and the hands and
names being sent. Pair only on a home network you trust, never on public or
shared Wi-Fi, and remove a device you lose or stop using. Anyone holding the
unlocked phone can use its pairing. A copied token cannot export, erase or
restore, but it can read saved hands and names and add hands.

Responses use `Cache-Control: no-store`. Same-origin scripts can read the token
and drafts and make requests.

The launcher disables proxy header trust. Local Vite marks non-loopback
peers as guests. Compose shares the backend network namespace and publishes
only loopback ports. Its `COACH_COMPOSE_LOCAL=1` exception assumes those
bindings and a trusted Docker network. Never enable it on a shared dev server
or republish the Compose ports. An unmarked relay that rewrites Host to
localhost and strips peer information can impersonate a local client.
See the [proxy checklist](docs/https-options.md).

**Recovery.** Drafts and unconfirmed saves live in local storage in plain text.
SQLite snapshots also contain drill data. History erasure purges managed copies
under a database writer lock. After a partial erase commits, Coach attempts a new
snapshot of surviving hands. Drafts on a device that is no longer paired stay in
its browser, in plain text, until someone discards them or pairs it again. Active tables, old backup locations, downloads,
cloud copies and browser data on other origins remain separate.
See [recovery and erasure](docs/coach-recovery.md).

Exact solves are cached for speed in `%LOCALAPPDATA%\PokerCoach\coach.exact-solves.sqlite`
(at most 32 MB, outside the synced project folder). The cache holds solver
strategies, not names or cards. "Delete all" in Saved data removes it too.
[LAN checklist](docs/practice-table-lan-checklist.md)

**Offline agent checkpoints.** Paired sessions persist performance values,
synthetic deal seeds and, when enabled, aggregate public opponent profiles and
showdown statistics. Card identities and raw deal order stay out of the
checkpoint. Independent seat orientations learn from their own settled hands.

**Slumbot benchmark.** `simulation/slumbot.py` talks only to Slumbot's public
bot-benchmark API (`slumbot.com/api/new_hand`, `/api/act`), which exists so
researchers can test bots against it.  No money is involved, no account or
credentials are used, hands are played one at a time, and requests back off
on errors.  It is an opt-in CLI (`python -m simulation.slumbot_cli`); tests
use an offline fake server.  It is not a client for any real-money site.

**Out of scope, unchanged.** Unattended play on poker sites, bot-detection
evasion, and real-money automation are not provided and will not be added.
