# Recovering Coach hands

Use the **localhost** address printed by the launcher on the host computer. Open **Coach → Saved data** for the live database path, export, import, backups and erase controls. People with access to this computer can read the data. Keep the computer, browser profile, database, backups and downloads private.

## Resume a manual hand

Open the same address in the same browser profile. Choose **Resume** to check the recorded position with the engine. Partial card selections, previous accepted actions, board, undo steps, bet entry, opponent, seat, blinds, stacks and speed settings travel with the draft. A step still waiting for advice can return to the previous accepted position. **Keep drafts and start another hand** leaves the old hand available when you next open Coach.

A **Save unconfirmed** hand may already have reached SQLite. Resume it, then choose **Retry save and continue**. Coach reuses the original request and save ID. A different hand gets a fresh ID even with the same cards and actions. Discarding the retry only removes the browser copy. Check **View hands** before entering that hand again.

- Recovery starts with the first hero card. Only manual heads-up entry writes drafts. Practice sessions, reviewed history, server advice and unrevealed cards never become drafts.
- Entries over seven days old or with a date in the future get a date warning. Coach keeps them until a decision. Discard unreadable entries individually. **Discard drafts** in Saved data removes all local retries and drafts for this database.
- Drafts are plain text in local storage. Another person using this browser profile can see them. Private browsing, blocked storage, a full device and clearing site data can prevent recovery. If storage fails, Coach warns before sending a save without durable retry protection. Keep that tab open.
- Use one tab per hand. Coach checks for changed drafts before updating them. Two simultaneous tabs can still race. The database enforces one saved hand per save ID.
- Browser storage is separate for each protocol, host and port. The database identity also depends on its path and a random token. If the host switches databases, return to the original location to recover its drafts. Changing the database path, deleting all history or replacing the database can make old drafts inaccessible. Clearing site data removes leftovers on that origin, including unrelated Coach preferences and practice seats.

## Move hands and profiles

1. Choose **Export JSON**. Save the file somewhere private. It includes opponent names, timestamps, cards, actions, hand identities and derived profile summaries. Drafts, drill attempts, table access keys and solve caches are separate.
2. On the destination host, choose the file under **Preview a Coach export**. The server checks the version, shape, dates, cards, actions, completed engine replay and profile summaries. The limit is 10,000 hands and 16 MiB of UTF-8 JSON.
3. Review the numbers to add and skip. Choose **Confirm import** or **Cancel**. The commit checks both the file and current database again. If either changed, preview again.

Older Coach versions could save a folded hand with extra board cards or opponent cards. On export and restore, Coach replays these hands and keeps only the board dealt before the fold. It omits the opponent’s unshown cards. Your original database and raw SQLite snapshots retain the original row. New logs and incoming JSON still require valid, fully replayable hands.

Coach appends missing hands in file order and keeps existing rows. It rebuilds reads from the combined history. Existing IDs with conflicting content reject the entire import. Distinct identical hands count separately. Repeating the same export skips existing IDs. Older hands without save IDs use a database identity and original row number. Independently upgraded copies of a legacy database can have different identities, so avoid importing both. A merge can put older hands at the end of the recent-play window. For an exact history order, start with an empty destination and a single complete export.

## Back up and restore

After a save, Coach creates a verified SQLite snapshot if none exists or if the newest is at least 15 minutes old. There is no timer. Use **Back up now** before moving a database or after important changes. Older databases with no new saves need a first manual backup. Coach keeps the five newest managed snapshots per database path. Each includes the whole SQLite database, including any drill data. Snapshot verification can briefly delay writes on large histories.

- Windows uses a database-specific folder under `%LOCALAPPDATA%/PokerCoach/backups`. Other hosts use `$XDG_DATA_HOME` or `~/.local/share` under `PokerCoach/backups`. Compose uses the separate `coach-backups` volume. `COACH_BACKUP_DIR` chooses a private root. Keep it outside web roots, shared folders and sync services. The **Backup folder** disclosure shows the exact location.
- Choose **Preview restore**. Coach checks the file digest, SQLite integrity, foreign keys and hand replays. **Confirm restore** merges missing hands and profiles into the current database. It preserves newer hands and leaves drill data alone. No file is swapped over a running database. A damaged or conflicting snapshot is refused. Try an earlier copy. A checksum detects damage, it cannot authenticate a file from another person.
- If the live database cannot open, stop Coach. Preserve the damaged file and any matching `-wal`, `-shm` or `-journal` files together in a separate private folder. Restart with the original database path and backup root so the new empty database finds the same backups. Preview the newest verified copy. This procedure recovers Coach history only.
- If a backup fails, the saved hand stays committed. Check Saved data, free space and directory permissions. Verify a new manual backup before relying on it. **Delete backups** removes managed copies without erasing live hands. A subsequent save starts backups again.

## Erase deliberately

Stop active practice tables first. They can save new hands on a timeout. Open **Saved data** and use **View hands → Erase hand** for one identified row, **Erase opponent** for one exact name or **Erase all Coach history** for every opponent. The last two require typing the name or `ERASE ALL`. The history sidebar also offers scoped deletion.

**Each erase removes all previous managed backups for this database path.** After a hand or opponent is erased, Coach immediately tries to make a verified backup of any remaining hands. No backup is created for an empty history. If the new backup fails, the erase stays in effect. Check **Saved data** for a warning and use **Back up now** after resolving the problem. The current browser removes the matching retry, that opponent's local drafts, or every draft for the database, respectively. Single-hand and opponent erases keep only hashes of retired manual save IDs to reject late retries. A full erase clears those hashes and changes the database identity. If backup removal fails, history is kept. Some backups may already have been removed.

Downloaded exports, copies under former backup roots, other databases, other browsers and cloud versions are outside these controls. Delete them separately where appropriate. If the browser lost a deletion response, check Saved data and local drafts before retrying. Drill attempts and active in-memory practice sessions are separate. These controls do not guarantee physical media sanitization.

## Sharing a table

The launcher exposes the built web page and API directly on a selected Private interface. LAN guests can use anonymous Coach advice, multiway estimates and their own in-memory practice tables with session review. Guest hands do not update owner profiles. Named reads, saved history, Drills, My leaks, downloads, uploads, backups and erasure require host access. A phone on the LAN is a guest even if it belongs to the owner. See the [LAN checks](practice-table-lan-checklist.md) and [access boundary](../SECURITY.md).
