# SOP: rebuild backups are removed with their meeting, and after 7 days

## What shipped
The old transcript and notes that `scripts/rebuild_meeting_from_evidence.py` saves in `AUDIO_DIR/rebuild-backups/` are now removed when their meeting is deleted, and otherwise 7 days after they were saved. Branch `fix/rebuild-backup-expiry`, stacked on `fix/audio-delete-orphans` (PR 296). No migration, no `.env` change, no API change.

## Why
The privacy policy says a deleted meeting's content goes with it. These files hold what people said, and nothing removed them: not meeting delete, account delete or any retention job. They were to be deleted by hand.

## How
| Piece | Decision |
|---|---|
| How long | **7 days** (`pipeline.REBUILD_BACKUP_DAYS`), the same as audio and the saved provider evidence a rebuild is made from. A fixed number in code, so a change to `audio_retention_days` does not move it. Nothing in the policy argues for longer: the file only exists to undo a rebuild |
| On delete | `services.delete_meeting` (also what team deletion calls) and `deletion.purge_user` call `pipeline.delete_rebuild_backups_of` after their commit. A file that cannot be removed is logged and never fails the delete |
| Sweep | `pipeline.delete_expired_rebuild_backups`, its own job in the worker's `hourly_jobs`. Removes files older than 7 days, and any whose meeting is gone (the retry for a failed removal) |
| Age | Read from the time in the file name, not the file's modification time, which a copy changes |

**What may be removed.** All must hold:

| Rule | Protects |
|---|---|
| Directly inside `rebuild-backups/`, itself a real folder and not a link | Everything else under the audio folder, and wherever a link points |
| A regular file, not a link or a folder | The same |
| Named exactly `meeting-<id>-<YYYYmmddTHHMMSSffffffZ>.json` with a real date | Anything a person put there under another name |
| Older than 7 days, or its meeting is gone and this database issued that id | A fresh undo file, also when the app is pointed at a wrong or restored database. The age rule does not ask the database |

## What's involved
`app/pipeline.py` (the two functions; `_deleted_meeting_ids` is now shared with the audio folder sweep), `app/services.py`, `app/deletion.py`, `app/worker.py`, `scripts/rebuild_meeting_from_evidence.py` (says how long the backup lasts; folder name now comes from `pipeline`), `pyproject.toml` (`F811` for the new test), `tests/test_rebuild_backup_expiry.py`.

## Verification
- `tests/test_rebuild_backup_expiry.py`, written first and seen to fail: meeting, account and team delete remove the meeting's backups and no other; the file the script really writes is one the sweep removes; 7 days; nothing else under the audio folder is touched; links are not followed; one stuck file does not stop the rest; the worker's hourly jobs run it with the bot provider down.
- Run locally: ruff, and `test_rebuild_backup_expiry`, `test_audio_orphans`, `test_meeting_delete`, `test_rebuild_meeting_from_evidence`, `test_admin`, `test_multi_team_moved` on a scratch Postgres. CI runs the rest.
- **Not verified on the server:** the folder was not listed, and `web` removing files that `worker` wrote is inferred from both running the same image as user `app`.

## Operate
**This removes files already on the server.** As last listed on 2026-12-07 there were backups for meetings 38, 39, 46, 51 and 53. All are now more than 7 days old, so the worker removes them on its first pass after the deploy (merging to `main` deploys by itself). After that those rebuilds cannot be undone. The meetings themselves, and their current transcripts and notes, do not change. To keep a file, copy it off the server **before** merging; a copy is then yours to delete.

See what is there (reads only):

```bash
ssh haven-respite 'cd /opt/beyric-note-taker && docker compose exec -T worker ls -l /srv/data/audio/rebuild-backups </dev/null'
```

- After the deploy the worker logs `deleted N rebuild backups`.
- **Roll back:** revert the commit and redeploy. Removed files cannot be brought back (they are not in the database backups).

## Follow-ups
- A backup written elsewhere with `--backup-dir` is not covered.
