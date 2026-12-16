# SOP: deleting a meeting now removes its audio

## What shipped
Deleting a meeting removes its audio folder, and the worker sweeps folders already left behind. Branch `fix/audio-delete-orphans` (PR open, not merged). No migration, no `.env` change, no API change.

## Why
The privacy policy says audio is deleted after 7 days and on delete. Found by reading the code on 2026-12-16 (not checked on the server):

| Step | What went wrong |
|---|---|
| Only `worker` mounted the `audiodata` volume | `web` had an empty `/srv/data/audio` of its own |
| Meeting delete runs in `web` (`services.delete_meeting`) | `rmtree` raised `FileNotFoundError`, which is passed over silently |
| The 7-day sweep (`pipeline.delete_expired_audio`) walks meeting rows | With the row gone, nothing ever looked for the folder again |

The same applied to team deletion (it calls `delete_meeting`) and to `scripts/delete_user.py` run in `web` (`ignore_errors=True`). Account deletion from the admin screen was not affected: the worker does it.

The existing test passed because it pointed `audio_path` at a local folder, so it never depended on what `web` mounts.

## How
| Piece | Decision |
|---|---|
| Delete | `web` mounts `audiodata:/srv/data/audio`, so all three web-side deletions work at once and immediately. Rejected: handing the removal to the worker (needs a queue or a marker, and "deleted" would be true only later) |
| Cost of that | The internet-facing process can now read and write every recording, and `rebuild-backups/` |
| Left-behind folders | New `pipeline.delete_orphan_audio`, run by the worker's `hourly_jobs` as its own job (also the retry if a delete fails). Not in `maintenance.run_hourly`: the `scheduler` runs those and has no audio volume |

**What the sweep may remove.** All must hold:

| Rule | Protects |
|---|---|
| Directly inside the audio folder, and named like a meeting id (`[1-9][0-9]*`) | `rebuild-backups/` and anything else kept there |
| A real directory, not a link or a file | Whatever a link points at |
| No meeting has that id. Folders are listed **before** the database is read | A live meeting, including one created during the sweep |
| The id is one this database has issued (not above the `meetings` id sequence) | Every recording, if the app is pointed at a wrong, empty or restored database |

## What's involved
`compose.yaml` (`web.volumes`), `app/pipeline.py` (`delete_orphan_audio`), `app/worker.py` (`hourly_jobs`), `tests/test_audio_orphans.py`. Doc lines that said `web` mounts no audio volume were corrected.

## Verification
- `tests/test_audio_orphans.py`: `web` and `worker` mount the volume (failed before the fix for `web`); the sweep removes a folder with no meeting; keeps the folder of a meeting in every status, `rebuild-backups/`, odd names, files, links and never-issued ids; one stuck folder does not stop the others; the worker's hourly jobs run it even when the provider is down.
- Run locally: ruff, and `test_audio_orphans`, `test_compose_services`, `test_meeting_delete`, `test_pipeline`, `test_maintenance`. CI runs the rest.
- **Not verified on the server.** No count was taken before the change, and the new mount has not been exercised there.

## Operate
Count left-behind folders (reads only). Run before the deploy to see how many there are, and about an hour after it: it should read 0.

```bash
ssh haven-respite 'cd /opt/beyric-note-taker && ids=$(docker compose exec -T db psql -U postgres -d notetaker -Atc "select id from meetings" </dev/null) && all=$(docker compose exec -T worker ls -1 /srv/data/audio </dev/null) && echo "left-behind audio folders: $(printf "%s\n" "$all" | grep -xE "[1-9][0-9]*" | grep -cvxF -e "$ids")"'
```

- The deploy recreates `web` and `worker` with the new mount. The sweep runs on the new worker's first pass, then hourly, and logs `deleted N left-behind audio folders`.
- **Roll back:** revert the commit and redeploy. Folders the sweep removed cannot be brought back (they are not in the database backups, and are not meant to exist).

## Follow-ups
- `rebuild-backups/*.json` hold a meeting's words and survive both meeting deletion and the 7-day rule; today they are removed by hand only (`docs/sop/2026-11-16-rebuild-meeting-from-evidence.md`).
- The meeting delete test stubs `audio_path`; the compose test is what now guards the mount.
