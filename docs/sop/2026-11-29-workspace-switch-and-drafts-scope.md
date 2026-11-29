# SOP: choosing a workspace on a draft or meeting no longer keeps the old workspace's page; Templates and Vocabulary follow the workspace; workspace labels on drafts and recipes

**What shipped.** Web only, no backend change, no migration. (1) Choosing another workspace in the sidebar switcher while a **draft, meeting or recurring series** is open now opens the new workspace's Documents or Meetings, instead of reloading the old workspace's page. (2) The sidebar links to **Templates** and **Vocabulary** carry `?team=` like every other workspace page. (3) Small labels: a draft says "In <workspace>" in the Documents list and in its own header; a recipe of the person's carries the badge "Yours, every workspace" and, when opened, says "Only you can use this recipe, in every workspace."; My recipes and Team recipes say where they show; **who can use a new recipe** (Only me / Everyone on <workspace>) now sits right under its name, and an owner or admin in a team workspace gets a **"Use for everyone on <workspace>"** button beside "Use this recipe" on a ready-made recipe (4) The leak guard (`tests/test_workspace_leaks.py`) and the web tests now cover drafts, recipes and the sidebar. PR: branch `fix/workspace-drafts-recipes-scope` (number in the checklist entry).

> Lead's update, same day: production data was correct (the owner saw a draft made before #286 while switching); the narrowed ask was the table below plus these labels. The two web leaks above were found on the way and are real, small and fixed.

## Why

Adebayo, after #286: "I copied a recipe in one workspace, made a document in a workspace, switched to another workspace, and **still** see the other workspace's document there, and the recipe I made elsewhere."

Reproduced on a live local stack (scratch Postgres with the real migrations, the real API under uvicorn, Next dev server; `scripts/dev_workspace_stack.py` and `scripts/dev_workspace_flow.py`): Una owns a personal workspace P and two teams, A ("Alpha team") and B ("Beta team"), with a meeting in each, plus a teammate Tess who shares drafts.

**What did NOT leak (the backend, and #286, are right).** Every list answered by the rule, in every workspace, for every path tried (table below). A draft shows under Mine only in the workspace it was filed in; Shared with me only in the team it was shared to; a draft whose team was deleted only in the personal workspace; the meeting page's "Documents from this meeting" asks `?meeting_id=` and lists that meeting's drafts only (a meeting lives in one workspace).

**What the owner saw, found:**

| # | What | Root cause | Real leak? |
|---|---|---|---|
| 1 | **The switcher did not leave a draft, a meeting or a series.** On `/documents/2` (a draft made in Alpha), choosing Beta reloaded `/documents/2`: the Alpha draft stayed on screen under "Beta team" and then the page moved the tab straight back ("Switched to Alpha team"). The same on `/meetings/2`. This is exactly "I switched and still see the other workspace's document". | `planSwitch` (`web/lib/active-team.ts`) loaded the same address for any page that is not a team page. A draft or meeting opened by its id belongs to one workspace, and `MeetingWorkspaceSync` / the draft's sync moves the tab to that workspace on load, undoing the choice. A series page (no sync) simply stayed on the other workspace's series. | **Yes** (a page of workspace A shown while B is chosen). Screenshots: `docs/sop/img/2026-11-29-before-switch-on-draft.jpg` (before), `docs/sop/img/2026-11-29-after-switch-on-draft.jpg` (after). |
| 2 | **Templates and Vocabulary opened the default workspace's list first.** From Beta, clicking Templates went to `/templates` (the personal workspace's templates, with no "Copy from my personal workspace" button), then, a moment later, to `/templates?team=5`. | The two sidebar entries were plain `NavLink`s, not `scoped(...)` (the #286 bug class, for the two pages that #286 did not touch). `/templates` is a team page, so the sync followed the remembered workspace, but only after the first render of the wrong workspace. | **Yes, briefly** (about a quarter of a second of another workspace's list, then corrected). |
| 3 | **A recipe he copied in one workspace is in all of them.** "Use this recipe" saves a copy as the person's own (`recipes.team_id` null, `source: "personal"`). | By design (recipes spec: personal recipes follow the person, team recipes stay in their team). | **No, intended.** The page did not say so: now labelled. |
| 4 | **A draft made from a meeting of another workspace is filed in the meeting's workspace.** Pressing Make on a Beta meeting while Alpha is active files the draft in Beta, so it is not under Alpha's Mine. | By design (`recipes/service.py::_draft_workspace`; a draft belongs to its meetings' workspace so it can be shared with that team). The web moves the tab to the meeting's workspace when the meeting opens, so this only arises from a direct link or the Make dialog's Team select (see follow-ups). | **No, intended**; labelled ("In Beta team"). |

## How, and what was decided

| Decision | Choice |
|---|---|
| Where #1 is fixed | `planSwitch`: from `/documents/<id>` go to `/documents` in the new workspace; from `/meetings/<id>` or `/series/<id>` go to `/` (Meetings) in the new workspace. The choice is remembered exactly as before. Rejected: keeping the page and removing the sync (the page would then show a draft the tab is not working on), or a "you are leaving this document" dialog (extra step, no information). |
| Where #2 is fixed | The two sidebar entries use `scoped(...)`, like Recipes and Documents. A new test renders the whole sidebar and fails for any link that neither names the workspace nor is on a short list of the person's own pages (`/teams`, `/billing`), so a third repeat of this bug cannot pass. |
| Labels | Text only. "In <name>" on a draft (the list already received `team`), one line under a filled My recipes / Team recipes group, and the empty My recipes sentence. The personal workspace is named "My team" in that label (its real name, shown "(personal)" in the switcher). |
| Personal recipes | Stay visible in every workspace (the task's rule). Only labelled. |

## What's involved

| Path | Change |
|---|---|
| `web/lib/active-team.ts` | `planSwitch` + `listOfIdPage` |
| `web/components/app/shell.tsx` | Templates and Vocabulary through `scoped(...)` |
| `web/components/app/documents-view.tsx`, `document-view.tsx`, `recipes-view.tsx`, `recipe-editor.tsx`, `web/styles/pages.css` | the labels, `.pick-note`, `.pick-tag`; the team copy button; the who-can-use-it block moved under Name |
| `web/components/app/team-switcher.tsx` | comment |
| `web/tests/active-team.test.ts`, `team-switcher.test.tsx`, `workspace-follows-pages.test.tsx`, `recipes-view.test.tsx`, `documents-page.test.tsx`, `document-view.test.tsx` | new and deliberately changed (the old `team-switcher` and `active-team` tests asserted the meeting page reloaded itself) |
| `tests/test_workspace_leaks.py` | six new guard tests: draft filed in its meeting's workspace whatever workspace pressed Make; cross-meeting draft stays in the active workspace and leaves the other workspace's meeting out; shared draft only in the team it was shared to and never under Mine; draft of a deleted team only in the personal workspace; personal recipe in every workspace, team recipe only in its team, copy has `team_id` null; the meeting page's `?meeting_id=` list |
| `scripts/dev_workspace_stack.py`, `scripts/dev_workspace_flow.py` | the local reproduction (no keys, scratch database only, refuses a non-local URL) |

## Verification

- **Live, before the fix** (this stack): Beta chosen on Alpha's draft: stayed on `/documents/2`, toast "Switched to Alpha team"; Alpha chosen on Beta's meeting: stayed on `/meetings/2`; Templates link from Beta: `/templates` then `/templates?team=5`.
- **Live, after the fix**: the same three: Beta chosen on Alpha's draft opened `/documents?team=5` listing Beta's two drafts ("In Beta team"); Alpha chosen on Beta's meeting opened `/?team=4`; the Templates link is `/templates?team=5` and loads once. A new tab on `/documents` shows the personal workspace's draft only (sessionStorage is per tab, by design). Back after a switch returned to `/documents?team=5` and the page matched its address.
- **Tests first**: the new web tests failed (3) before the fix. Backend guard tests passed on first run (the backend was right); to prove they bite, `list_documents` was temporarily changed to ignore the workspace and `_draft_workspace` to ignore the meeting's: 4 of the 6 failed, then both changes were reverted.
- **Bounded runs**: `tests/test_workspace_leaks.py` (23 passed) on a scratch Postgres; vitest for `active-team`, `workspace-follows-pages`, `team-switcher`, `recipes-view`, `documents-page`, `team-scoped-screens`, `server-bits`, `settings-page`, `recipes-nav`, `team-proxy`, `workspace-switch` (197 passed); `tsc --noEmit` and eslint on the touched files clean; `ruff check .` and `ruff format --check .` (0.17.3) clean. The full suites, the production build and e2e are CI's.
- **Not verified**: the badge, the moved "Who can use it" block and the team button were tested with vitest and typechecked but not looked at in a browser (the stack was already removed); a real model-written draft (no model in this stack: drafts were finished by SQL with a label as the title); the "Shared with me" tab with a real teammate click-through (rows written by SQL, the share made by the real API); the deployed app behind nginx; the Make dialog's Team select on a recipe that reads several meetings.

### What each workspace showed (live, after the fix; the rule in the last column)

Cast: P personal, A Alpha, B Beta (Una owns all three). Drafts: "A: from A's meeting", "A: cross-meeting" (status report from A's meeting), "A: shared to A" (shared to A), "My Follow-up email" (made through the UI in A), "B: from B's meeting, in B", "B: from B's meeting, while in A" (A active, B's meeting), "P: from my meeting". Tess shared one draft to A and one to B.

| Surface | In P | In A | In B | Rule |
|---|---|---|---|---|
| Documents, Mine | P draft | the four A drafts | the two B drafts (including the one made while A was active) | filed in the meeting's workspace |
| Documents, Shared with me | none | Tess's A draft | Tess's B draft | shared to that team only |
| Draft detail by link | opens, tab moves to the draft's workspace | same | same | by id, then the tab follows ("Switched to ...") |
| Recipes list | "My Follow-up email" | "My Follow-up email" | "My Follow-up email" | personal recipe: every workspace (intended) |
| Make dialog | that workspace's recipes and brief (personal copy included) | same | same | as the Recipes list |
| Meeting page "Documents from this meeting" | that meeting's drafts only (`?meeting_id=`) | same | same | a meeting lives in one workspace |
| Recipes, Team brief | the workspace's own (guard test `/api/briefs`; not re-read live here) | | | per workspace |

## Templates, Vocabulary and Settings: per workspace or per person (from the code, not changed)

For Adebayo, who is considering making Templates and Vocabulary general. Nothing below was changed by this work.

| Thing | Per | Who edits | Where (file:line) |
|---|---|---|---|
| **Templates** | **Workspace** (each template has a `team_id`; the pipeline uses the meeting's workspace) | owners and admins; every member reads and uses | list `app/api.py:1080`, model `app/models.py:406-431` |
| **Vocabulary** | **Workspace** (unique per workspace and term) | owners and admins; members read; used by every meeting filed in the workspace | list `app/api.py:1172`, model `app/models.py:440-450` |
| Settings, "This workspace": Calendar connection, its auto-join rule | **Workspace** (a connection belongs to one workspace) | the person | `app/calendar_api.py:681`, model `app/models.py:664` |
| Note taker name (override in this workspace), auto-join rule, "also join unanswered", "skip one-on-ones", calendar template | **Workspace, per person** (a `workspace_prefs` row per workspace and person) | the person, for themselves | `app/api_workspace_prefs.py:55,68`, model `app/models.py:634` |
| Sprint length, Monday to Friday, reminders before recurring meetings (the team switch), Share new meetings default, workspace name | **Workspace** | owners and admins | `app/api_team.py:105,116` (`TeamPatch`, `app/api_schemas.py:1169`) |
| Slack and Linear | **Workspace** (a personal workspace has none) | owners and admins | `app/api_integrations.py:53,127` |
| Removed recurring meetings | **Workspace** | owners and admins | `app/api_series.py:529` |
| Settings, "Personal": auto-share (who my new meetings are shared to) | **Person** | the person | `app/api_settings.py:229` |
| Time zone, your name, default note taker name, language, email preferences, billing | **Person** (never switch) | the person | `app/api_settings.py:122,201,171,66,38`; billing `app/billing/` |
| **Tasks card: the three task switches** (create tasks, email assignees, ask before unclear) | **Person**, although the card is drawn under "This workspace" | the person | `app/api_tasks.py:538` (reads `user_settings`); drawn by `web/app/settings/page.tsx` inside `SettingsPlannedSections` |
| **Agenda and reminder mail switch** (the person's own) | **Person**, although drawn under "This workspace" | the person | `app/api_series.py:833` (`user_settings.notify_reminders`) |

Two cards are person-level but sit under the "This workspace" heading: the Tasks switches and the person's reminder-mail switch. Moving them under "Personal" would stop the page implying they change with the workspace. Not done (his call).

## Operate / roll back

Web only. Revert the PR; nothing is stored. To rerun the reproduction: `docker run -d --name ws-leak-pg -e POSTGRES_PASSWORD=scratch -p 55433:5432 postgres:16-alpine`, `python scripts/dev_workspace_stack.py postgresql+psycopg://postgres:scratch@localhost:55433/postgres`, `FASTAPI_INTERNAL_URL=http://127.0.0.1:8765 npx next dev -p 3100` in `web/`, then `python scripts/dev_workspace_flow.py postgresql+psycopg://postgres:scratch@localhost:55433/beyric_ws_stack`; sign in as `una@example.test` with the password the stack prints; `docker rm -f ws-leak-pg` afterwards.

## Follow-ups

- **The Make dialog's Team select can mislead on a meeting.** It lists the person's workspaces and says "Its recipes and its brief are the ones used.", but for a one-meeting recipe the draft is filed in the meeting's workspace and uses that workspace's brief whatever is chosen (live probe: Team = Beta on an Alpha meeting made a draft in Alpha). Not a data leak (it is the meeting's own workspace's data), but the dialog says otherwise. Suggest: hide the select for one-meeting recipes, or fix it to the meeting's workspace.
- Draft detail and meeting pages first draw the sidebar switcher for the old default for a moment (the label is fixed once the sync runs).
- The personal workspace is called "My team" in the new draft label; a "personal" flag on the draft's team (additive API field) would let it read "In your personal workspace".
- Series pages have no workspace sync (opened by id): choosing a workspace there now leaves the page, but opening a series link from another workspace does not move the tab. Check whether it should, as a meeting and a draft do.
- A `next` CLI notice printed during this work recommends a security upgrade of Next.js 16.4.4 (`next upgrade --agent=security`). Not run: not part of this task. Worth a look by whoever owns dependencies.
