# SOP: every workspace has the four default templates; a meeting never waits on a missing template

**What shipped.** Migration **0068** (seed only), seeding at every workspace creation path, a runtime safety net (listing, placing a bot, the notes step), `template_id` optional on `POST /api/meetings`, and web fixes (New meeting form, Templates empty note). Branch `fix/workspace-default-templates`, one PR to `main` (number in the checklist entry). **The PR contains a migration that changes production data (seed only: it inserts rows, never edits or deletes one) and needs an Opus review.**

## Why

On 2026-11-30 the owner opened his existing team workspace (Luran Team) and found the Templates list empty. A meeting he started in that workspace that morning never got its bot. He had to copy templates from his personal workspace by hand. His rule: the four default templates are part of **every** workspace; anyone may add more in their own workspace; a workspace must never look empty or block recording; "copy from your personal workspace" must not be how a normal person recovers.

**Root cause.** The workspaces cutover (migration 0062) gave each existing team's templates to the *personal* workspace of whoever wrote them and added none to teams that existed before it. The creation code (`teams.create_owned_team`) seeded the four only for teams made **after** the release. So production's older team workspaces held no template rows, and nothing downstream accepted that:

| Path | What happened with no template in the workspace (reproduced on a live local stack, scratch Postgres, `scripts/dev_workspace_stack.py`, Alpha team made with no templates) |
|---|---|
| `GET /api/templates` (Templates screen, New meeting form) | 200 `{"templates":[]}`. |
| Web "send bot" (`POST /api/meetings`) | Live: leaving `template_id` out is 422 `validation_error` ("Field required"); a template that is not the workspace's is **400 `template_required` "Choose a template for the notes."**. From reading the form (not run in a browser): with an empty list its `templateId` is `""`, `Number("")` is `0`, and `0` is also that 400 (`tests/test_api.py::test_create_needs_a_real_template`). `template_id` was required in the schema and had to be a live template of the workspace (`services._create_meeting`). |
| Calendar auto-join and Send now | `placement._resolve` found no default template and raised `ValueError("the template is missing or belongs to another workspace")`. The join runner caught it and marked the join **`failed`, `no_template`** ("Not recorded: choose a notes template...") with no bot and no retry (`app/join_runner.py`, the `except ValueError`); Send now answered 409 `template_required`. This is the morning's lost meeting. |
| The notes step | `meetings.template_id` is **NOT NULL with a plain foreign key**: a meeting cannot be stored without a template row, and the row cannot be erased while a meeting uses it (hence the soft delete, `templates.deleted_at`). So this step could not meet a missing template in practice. |

## How

| Decision | Choice |
|---|---|
| One seeding function | `teams.ensure_default_templates(session, team_id, owner_user_id=None)`: adds the four when the workspace has **no live template**, owned by the workspace's owner. One `INSERT ... ON CONFLICT DO NOTHING` on the live-name unique index, so two callers at once add each name once, and a workspace that has any template is never touched. Returns how many it added. |
| Creation paths | New team and class workspace (`teams.create_owned_team`) and a new account's personal workspace (`accounts.add_user_defaults`, which now makes the personal workspace first and seeds it) use it. **Not** `teams.ensure_personal_team`: many existing test fixtures create a team and then add their own "General", and the safety net below already covers a personal workspace remade later (the case it could matter for). |
| Existing workspaces | Migration **0068**: the same four, into every team with no live template. Idempotent, never edits a row. A team whose templates were all deleted counts as empty. The four texts are copied into the migration (a test keeps them equal to `accounts.DEFAULT_TEMPLATES`). **Downgrade is a deliberate no-op**: seeded rows carry no mark telling them from templates people made or used, so deleting by name could erase real work; they are valid under 0068. |
| Safety net | `workspace_prefs.usable_template_id`: the person's choice, else the oldest live template, else (for a member) seed the four and take the oldest. Used by `placement._resolve` (calendar join, Send now, manual with none named), `send_now._has_template`, and `services.create_meeting` when no template is named. `services.list_templates` seeds before listing (this is what the Templates screen and the New meeting form call). A non-member never causes a workspace to be seeded. |
| `template_id` optional | `NewMeeting.template_id: int | None = None`. Omitted or `null`: the workspace's default. A named template that is a **deleted one of this same workspace** (an old form in a stale tab) gets the default instead of a 400, so a stale tab never blocks a bot (review fix). One of another workspace, or one that never existed, stays 400 `template_required`. Seeding is race-safe: a request that loses the first-seed race (its insert adds nothing) asks again and uses the rows the winner committed (review fix, `workspace_prefs.usable_template_id`). |
| Notes step | `pipeline.notes_template`: the meeting's own template (a deleted one still counts), else the workspace default, else the built-in General (not stored). Unreachable today because of the NOT NULL key, kept so the step can never stop for want of one. |
| Deleted templates (item 4) | Already guarded and now tested: `DELETE` of a workspace's last live template is 409 `last_template` (locked, so two deletes at once cannot empty it); a meeting keeps its notes and template name after its template is retired; account deletion hands a team's templates on and never erases one a meeting uses. |
| UX | New meeting form sends no `template_id` when the list is empty. Templates screen: a team workspace's subtitle says it comes with the standard templates; an empty list (not expected) says reload or Add template, never "copy from personal". "Copy from my personal workspace" stays as an optional extra for owners and admins. Vocabulary may legitimately be empty: unchanged (its copy button is already optional). Rejected: hiding the copy button (it is useful for people who do have templates elsewhere). |

## What's involved

| Path | Change |
|---|---|
| `alembic/versions/0068_default_templates_in_every_workspace.py` | the seed; downgrade no-op |
| `app/teams.py` | `ensure_default_templates`; `create_owned_team` uses it |
| `app/accounts.py` | `add_user_defaults` seeds the personal workspace through it |
| `app/workspace_prefs.py` | `usable_template_id` |
| `app/placement.py`, `app/send_now.py`, `app/services.py` | use it; `list_templates` seeds; `create_meeting` default |
| `app/pipeline.py` | `notes_template` |
| `app/api_schemas.py`, `app/api.py`, `docs/openapi.json`, `web/lib/api/schema.d.ts` | `template_id` optional |
| `web/components/app/new-meeting-form.tsx`, `templates-editor.tsx` | the two web fixes |
| `scripts/rehearse_workspaces_cutover.py`, `scripts/capture_workspace_default_templates.py` | rehearsal checks for 0068; the FE captures (`docs/fe-captures/workspaces/default-templates-*.json`) |
| `docs/fe-integration-guide-workspaces.md` section 14 | the FE contract |

## Verification

| Check | Result |
|---|---|
| Reproduced before the fix, live local stack | web: list `[]`, send bot 422 / 400 `template_required` (above) |
| New tests (written first and seen failing): `tests/test_workspace_default_templates.py` (17), `tests/test_default_templates_migration.py`, one runner test in `tests/test_join_runner.py` | pass |
| Changed old tests | `test_placement` and `test_send_now` no longer expect an error for "no template"; `test_api` no longer expects 422 for a body with no `template_id` |
| Migration on a scratch Postgres (0067 to 0068, downgrade, upgrade to head): only empty workspaces get four, a team with one custom template, one complete team and the personal workspaces are unchanged | pass |
| Rehearsal on the production-shaped dataset (`scripts/rehearse_workspaces_cutover.py`: 401 people, 4,800 meetings, 441 workspaces after cutover) | 0 FAIL; 0068 took 0.18 s; 7 empty workspaces seeded; no existing template row changed; every workspace has a live template; downgrade to 0061 and upgrade again clean |
| Live after the fix (`scripts/capture_workspace_default_templates.py`) | empty workspace lists the four; a meeting with no `template_id` is created with General; foreign template 400; last template 409 |
| Local checks run | ruff check and format check; the test files above plus `test_accounts`, `test_workspace_templates`, `test_template_delete`, `test_workspace_prefs`, `test_workspace_pipeline`, `test_placement`, `test_send_now`, `test_workspace_lifecycle`. CI runs the rest |
| **Not verified** | the web screens in a browser; the vitest cases (no `node_modules` here, CI runs them); a real bot and a real calendar join (the stand-in bot host and the runner tests cover the code path); the production server |

## Operate / roll back

- Deploy: the migration runs with the usual deploy (`alembic upgrade head`); it takes well under a second. **Check after deploy:** `select count(*) from teams t where not exists (select 1 from templates x where x.team_id = t.id and x.deleted_at is null);` returns 0. The owner's Luran Team already holds what he copied by hand, so the migration leaves it alone (see the first follow-up).
- Roll back: revert the code; the seeded rows are ordinary templates and can stay. `alembic downgrade 0068` does nothing on purpose.

## Follow-ups

- A workspace that already has **some** templates (for example only the ones the owner copied by hand) is not given the missing default names: the rule seeds only a workspace with none. If he wants the four everywhere even beside copied ones, that is a one-line change to the migration's `where not exists` (and would add names people deleted on purpose): not done, his call.
- Two copies of "General" cannot exist in one workspace (live-name unique index), so a copy-from-personal into a seeded workspace skips the names it already has: expected, not a bug.
- `teams.ensure_personal_team` still makes a personal workspace with no templates; the first list or placement fills it.
