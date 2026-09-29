---
name: claude-sync
description: Pack all Claude Code conversations, memory, global config and workstreams into a single zip, and unpack that zip on another machine to keep them in sync. Use when the user wants to move, mirror, back up or restore their Claude sessions / memory / workstreams between devices (laptop to desktop), or says "sync my conversations / Claude state", "pack it", "back it up", "restore from this zip", or gives a zip location to load. The user should NOT need to supply paths; derive everything from their environment.
---

# claude-sync

Moves Claude Code state between machines: every conversation, memory, `CLAUDE.md`, `settings.json`, skills, agents, commands, and every folder named `workstreams` under the cloud folder and home (4 levels deep). Credentials and secret-looking files (`.env*`, `*.pem`, `*.key`, `*secret*`, `*credential*`, `id_rsa*`, `*.pfx`, `auth.json` and similar) are never packed and never restored. The engine is `sync_claude.py` next to this file (Python 3.8+, standard library only, Windows, macOS and Linux; version 3.1.2). The user never types paths; the engine derives them from the machine.

## First: the desktop app must be closed for unpack and register

The Claude desktop app keeps conversations in memory and writes them back, which can undo what unpack or register changes. So the engine refuses `unpack --yes` and `register` while the app runs (exit code 4). Before either:

1. Tell the user to fully quit Claude: right-click the Claude icon in the system tray (menu bar on macOS) and choose Quit. Closing the window is not enough.
2. The command then runs from a terminal (PowerShell or Terminal), not from a Claude chat. If you are running inside the desktop app, you cannot run these yourself: run the dry run, then give the user the exact command to paste. Run it yourself only when the app is not running (for example Claude Code in a terminal).

Never pass `--app-running-ok` unless the user insists after hearing that records may be reverted.

## Pack

```
python "<skill-dir>/sync_claude.py" pack
```

Writes `<OneDrive, Dropbox or iCloud>/claude-sync/claude-<host>-<date>.zip` (the home folder if there is no cloud folder). Pack works with the app open, but a conversation the app has not saved yet is missing, so quitting first gives a complete bundle. Tell the user the path, size and counts, the list of skipped secret-looking files, and repeat every WARNING line. A warning about an absolute personal path in `CLAUDE.md` or `settings.json` means that path will not exist on other machines: make the instruction skip silently when the path is absent, and make hook commands relative (for example `$CLAUDE_PROJECT_DIR`) with an existence check. Wait until the cloud client has finished uploading before unpacking elsewhere.

Options, only when relevant: `--no-sessions` (memory and config only), `--days 30` (recent conversations only), `--full-workstreams` (heavy artifacts too), `--out <path>`.

## Unpack

1. `python "<skill-dir>/sync_claude.py" unpack --zip "<zip>" --dry-run` (allowed while the app runs; it warns).
2. Summarize the plan: files to write, newer local files kept, path remaps, the desktop app account folder, and the conversations it would add to the app's list or retitle (the dry run lists each one: last activity, title, project folder; never message content). Get a clear yes.
3. With Claude fully quit, from a terminal: `python "<skill-dir>/sync_claude.py" unpack --zip "<zip>" --yes`
4. Start Claude again.

On a machine without the skill, use the engine inside the zip: `python -c "import zipfile;zipfile.ZipFile(r'<zip>').extract('sync_claude.py', r'<folder>')"`, then run `<folder>/sync_claude.py`. An older installed skill would redo old bugs; check `--version` says 3.1.2.

What unpack does:

- **Newer wins, file by file.** Identical files are skipped. A local file that the bundle's copy extends (an older or cut-off copy) is replaced; a local file that extends the bundle's copy is kept. Otherwise conversations by their last message time, memory by its `modified` field, the claude-sync skill by its `VERSION` (the running copy is never replaced by an older one), everything else by modification time. When two source folders land on one folder here (a local and a OneDrive `workstreams`), the newer copy of each file wins. `--force` overwrites newer local files too, but never the running claude-sync.
- **Writes every file whole** (temp file, flush, rename) and restores its original modification time. If a run is interrupted, run the same command again: it finishes without `--force`.
- **Backs up only what it will change** (overwritten files and the app records of the bundle's conversations) to `~/.claude/backups/pre-unpack-<time>.zip`, prints its size, and keeps the last 3 (`--keep-backups N`). To undo: `unpack --zip <that backup> --yes` puts those files back.
- **Remaps paths** to this machine (other username, a Desktop redirected into OneDrive under any name, another repo root) in folder names and file contents. `--remap "OLD=NEW"` adds one, `--no-remap` turns it off.
- **Merges `MEMORY.md` line by line** against the copies both machines last shared: a line pruned on either machine stays pruned, lines only one machine has survive, and when both edited the same line the newer side wins.
- **Registers conversations with the desktop app** the way the app does it: its own title (renamed, AI title, or first prompt), created and last activity times, archived and pinned flags, so the list shows the right names in the right order. A rename made without a new message syncs too (the newer record wins). It skips conversations deleted in the app and headless SDK runs. `--no-register-desktop` turns it off.
- **Refuses a bad zip before changing anything**: entries that would write outside their folder (exit 2), or a half-synced or damaged zip (exit 2: wait until it has fully downloaded, then retry).

## Account folders: same PC, another Claude account

The app keeps its conversation list per Claude account (`claude-code-sessions/<account>/<org>`). The engine registers into the account the app is signed in to now (read from the app's own `config.json`), never into another account because it was used more recently. If that account has no folder yet, or the engine cannot tell the account (no marker, or the marker names another account than the one with the newest conversation record), it stops (exit 5), changes nothing, and lists the account folders with their record counts and newest times; the user then either opens one conversation in that account first (which creates its folder) or picks one with `--account <id> --org <id>`.

On the same PC and the same Windows user, the conversation files are already on disk (they belong to the Windows user, not to the Claude account). So after signing the app in to another account, the step that matters is `register` into that account: open the Code tab in the new account and start one conversation, fully quit Claude, then `register --dry-run` and `register` from a terminal. Conversations deleted in any account on this machine stay out of the list. A conversation the old account already lists gets that record's created, last activity and last focus times and its archived and pinned flags, so the new list has the old one's order and flags, and a name you gave it there arrives as your rename (so the app does not replace it with an AI title later) (a record written by claude-sync 2.x lends its times and flags only, never its first-prompt title, and a later last message still wins over its stale time); one the old account never listed gets the conversation's own times.

## Repair or re-link

```
python "<skill-dir>/sync_claude.py" register --dry-run
python "<skill-dir>/sync_claude.py" register
```

The dry run prints the counts and lists each conversation it would add or retitle (last activity, title, project folder; never message content). Adds conversations the app does not show yet (only in folders the app has opened) and repairs records written by claude-sync 2.x (first prompt titles, a fixed model id); a native record whose title simply is a short first prompt is left alone. It backs up the records it changes to `~/.claude/backups/pre-register-<time>.zip`. Safe to run again. If it names folders the app has not opened, open each once in the desktop app, quit fully, then run `register` again.

## Rules

- Never pass `--yes` without the user's clear yes.
- Exit codes: 1 stopped midway (every written file is whole; run again), 2 bad, unsafe or damaged zip, 3 no `--yes`, 4 desktop app running, 5 account folder not chosen.
- Never bundle or restore credentials or secret-looking files (the engine refuses).
- Tests (in the skill's source folder): `python -B test_sync_claude.py` builds fake machines in a temp folder and prints `N passed, M failed`.
