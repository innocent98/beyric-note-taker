# SOP: A meeting recorded in a team workspace is shared with the team by default (fix for "private to me")

**What shipped.** Migration `0067` switches `teams.share_new_meetings` on for every team workspace, so a meeting recorded in a team made before the Workspaces release is shared with that team from birth, like in newer teams. The meeting page's sharing card now says what is true in a team workspace ("Shared with <team>" with **Keep private**, or "Private to you" with **Share with <team>**), and the Share notes dialog lists the team's members to tick. One additive API field (`kept_private`). PR: `fix/team-meetings-shared-by-default` into `main` (#290). **Contains a migration that changes production data; needs an Opus review. Not merged.**

## Why

2026-11-30 the owner held a meeting in Luran Team (three other members) and the meeting page said "Share with a team: this meeting is private to me". Design D4 says a meeting born in a team workspace is shared with it by default, and "keep private" is the per-meeting exception.

**Root cause (reproduced live first).** Not a code path that skips sharing: `teams.birth_share_team_id` runs for every creation path (the web "send bot" `POST /api/meetings` and the calendar auto-join both go through `placement.place_bot`, the one place a meeting row is made) and for every recorder role. It honours the team's stored `share_new_meetings`. Teams made after the release get true (`teams.create_owned_team`), but `0063` let every existing team keep its stored value and until the release the column default was false: so every pre-release team is stored false and its meetings (owner, admin and member alike, web and calendar) were born private. Rehearsal on a scratch database (production's shape: chain to `0066`, then Luran Team stored false, Class Team stored true; owner, admin, member; both paths): before the change all 6 meetings in Luran Team had `shared_team_id` null, all 6 in Class Team had it set; the personal workspace was private. The card's old wording ("Share with a team", a team picker, "Private to you") was written for a person with several teams, and read as an extra chore.

## How, and what was decided

| Decision | Choice |
|---|---|
| The default | The birth rule is unchanged: team workspace + recorder in it + team switch on. The data was wrong, so **migration `0067`**: `UPDATE teams SET share_new_meetings = true WHERE NOT is_personal AND NOT share_new_meetings`. A personal workspace never shares (the rule ignores the flag there; it stays false). Rehearsal: **1 team** changed (Luran Team); the production count is unknown until it runs (the SQL `select count(*) from teams where not is_personal and not share_new_meetings` gives it before deploying). |
| Team's own off switch | Kept: Team screen, "Share new meetings with the team" (owners and admins). The explanation under it was out of date (it said members share their own); it now says what On and Off do and that recorded meetings do not change. |
| Honest limit of the migration | The database does not say WHY a flag is false. **It also switches sharing back ON for any team whose owner switched it off on purpose after the release** (the owner accepted this: production has two non-personal teams, both his). Mitigation: the switch is there; a recorder can Keep private. Rejected: only flipping teams created before the release date (would still miss none by data, but needs a created-at rule that is not stored for sure and leaves the same confusion for the others). |
| Keep private wins | Unchanged and covered: `kept_private` stops `apply_share_default`; only the recorder's own share clears it. |
| Meetings in flight at deploy | **No meeting that already has notes is touched; one still being processed at deploy time may be shared when its notes land.** `teams.apply_share_default` (`app/pipeline.py`, first notes only) shares an owner's or admin's meeting when its team's switch is on, so a meeting placed before the deploy whose notes are written after it, or a failed run retried later, is shared if its recorder is an owner or admin of a team switched on here. Accepted (two teams, both his). Pinned by `tests/test_pipeline.py::test_a_meeting_in_flight_at_the_flip_is_shared_when_its_notes_land`. |
| Existing private meetings | **Not touched, not offered in bulk.** A recorder shares each from its page with one click ("Share with <team>"). A "Share all my private meetings in this workspace" button was weighed and left as a follow-up: it needs its own endpoint, the per-meeting tasks and series re-homing for many meetings at once, and a confirmation wording he has not seen; it must also skip meetings kept private on purpose. Not small enough to ship inside a migration fix. |
| Card in a team workspace | `meeting-team-card.tsx`: when `meeting.workspace` is a team (not personal) and the viewer is the recorder: shared -> "Shared with <team>" + Keep private; private -> "Private to you" + "You kept this meeting private. Nobody in <team> can read it." (`kept_private`) or "Only you can read this meeting. Nobody in <team> can see it yet." + **Share with <team>** (`team_id = workspace.id`, no picker: sharing files a meeting in the team it is shared with). Move to team stays; its picker appears only when the person has more than one team. The Personal workspace keeps the old card. |
| `kept_private` on the detail | Needed to tell "you kept it private" from "never shared". Recorder only; false for everyone else; additive. |
| Share notes dialog | `share-dialog.tsx`: new "Members of <team>" list (avatar, name, email, checkbox, **Select all / Clear all**), shown only when the meeting is shared with its workspace's team; the sender is not listed; people named in the meeting who are on the team start ticked and are not drawn twice; "Someone outside the team" is the outside-email field. Recipients sent = ticked people + typed outside addresses only (the existing `ShareIn` rules and the 10-person limit apply). **No new endpoint:** the list is `GET /api/team/members` with `X-Team-Id = meeting.workspace.id`. |
| Privacy of the list | The route answers 404 `not_found` for a team the caller is not in (captured, and a test); the page now asks for the meeting's own workspace's members, not the person's default team; a private meeting lists no one. |
| Labels | The Settings card is now "Share my own new meetings with" (your personal rule) and the Team switch "Share everyone's new meetings with the team"; each hint line names the other and where it is. Web only. |
| Legal text | One phrase in the privacy page (both copies, `app/templates/privacy.html` and `web/components/legal/privacy-content.tsx`): "it is on for new teams" -> "it is on for every team workspace". **Flag for the lawyer review.** |

## What's involved

| Area | Files |
|---|---|
| Migration | `alembic/versions/0067_team_workspaces_share_by_default.py` (down revision `0066` for now: see Operate) |
| API | `app/api_schemas.py` and `app/api.py` (`MeetingDetail.kept_private`), `docs/openapi.json`, `web/lib/api/schema.d.ts` (regenerated) |
| Web | `web/components/app/meeting-team-card.tsx`, `share-dialog.tsx`, `meeting-view.tsx` (passes `teamName`), `web/app/meetings/[id]/page.tsx` (members of the meeting's workspace), `team-view.tsx` (switch text), `styles/pages.css`, `web/tests/helpers.ts` |
| Tests | `tests/test_team_share_default_migration.py` (2), `tests/test_team_meeting_sharing_card.py` (4), `tests/test_pipeline.py` (+2: meetings in flight at the flip), `web/tests/meeting-team-card.test.tsx` (+4), `web/tests/share-dialog.test.tsx` (+5), `web/tests/meeting-auto-share-label.test.tsx` (button now Keep private) |
| Captures and guide | `scripts/capture_team_meetings_shared.py`, `docs/fe-captures/team-meetings-shared/` (42 exchanges + `table.json`), `docs/fe-integration-guide-workspaces.md` section 14 |

## Verification

Run locally: `ruff check .`, `ruff format --check .`, `export_openapi.py` (regenerated), `npx tsc --noEmit`, `npm run lint` (4 pre-existing warnings), the touched test files and the migration tests (`tests/test_migrations.py` round trip included), `tests/test_workspace_birth_share.py`, `tests/test_auto_share_label.py`, `tests/test_legal.py` and the web files that render the meeting page. Not run locally, left to CI: the full suites. Live: the capture script runs the real migration chain to `0066`, seeds production-shaped rows, applies `0067`, and drives the real app over HTTP (stand-in bot and notes; the calendar path is `place_bot` with the request `join_runner` builds).

## Operate / roll back

Deploy applies `0067` (one UPDATE; instant). **Before deploying** count what it will change: `select id, name from teams where not is_personal and not share_new_meetings;`. Roll back by reverting the PR: the downgrade does nothing (the old values are not kept), so a team that should be off is switched off again on the Team screen. **Chain:** this migration is `0067` on `0066` and merges first; the default-templates change takes `0068` and chains on it (a migration that has shipped is never edited).

## Follow-ups

- "Share all my private meetings in this workspace" (one click, skips Keep private, confirmation text) for the meetings recorded before this fix.
- A mail or note to the team owner when `0067` ran, if he wants it said.
- The Move card's picker and wording for people on several teams could be simplified now that sharing is the workspace's.
