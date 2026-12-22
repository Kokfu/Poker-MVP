# Recovering Coach hands

Use the **localhost** address printed by the launcher on the host computer. To use your own phone, [pair it](#pair-your-phone). On the host, open **Coach → Saved data** for the live database path, export, import, backups and erase controls. People with access to this computer can read the data. Keep the computer, browser profile, database, backups and downloads private.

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

## Pair your phone

Pair your own phone or tablet once to give it full use of Coach.

1. On the host computer, open the localhost address, then **Coach → Saved data → Pair a phone**. A six-digit code appears. It works once, lasts five minutes and stops after five wrong tries.
2. On the phone, open the Wi-Fi address the launcher prints. Tap **Pair this device**, enter the code and give the phone a name.
3. The phone says **Paired as** and its name. It stays paired after either device restarts.

A paired device can save hands and use named reads, history, review, Drills and My leaks. Its practice table hands are saved in Coach. Exporting, importing, backups, restoring, erasing and managing devices need the host computer.

To remove a device, use **Remove** or **Remove all devices** in the same place. It is a guest from its next request. Hands it saved stay in Coach. Its open practice tables close, and the hand in progress there is not saved.

**Unsaved hands on a removed phone are kept.** A save that is refused stays on the phone for retry. Guest mode lists every kept hand with its cards and opponent, and discards one only when you ask. Pair the phone again with the same Coach database to resume or save them. A retry uses the original save ID, so a hand is never saved twice. A hand typed as a guest carries over when you pair. If all history was erased on the host, or the database changed, the phone still lists its old hands but cannot save them.

- The pairing and the drafts belong to the address the phone opened. If the host computer gets a new Wi-Fi address, the phone starts again as a guest there, and drafts stay under the old address. Reserving the computer's address in your router avoids this.
- Clearing the phone's site data, or private browsing, removes the pairing and the drafts. Pair again, and remove the old entry from the list.
- Open Coach by IP address. A paired phone is treated as a guest at a named address, such as one from an HTTPS proxy.
- The home network connection is not encrypted. See [what pairing does not protect against](../SECURITY.md).

## Sharing a table

The launcher exposes the built web page and API directly on a selected Private interface. Guests can use anonymous Coach advice, multiway estimates and practice tables with session review. Their hands, including 6-max hands, are not stored and do not update opponent profiles. Everything else needs the host computer or a paired device. A phone is a guest until you pair it. See the [LAN checks](practice-table-lan-checklist.md) and [access levels](../SECURITY.md).
