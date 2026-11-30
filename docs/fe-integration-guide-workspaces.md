# FE integration guide: workspaces

**Status.** Foundation shipped in PR #270 and #274; sections 10 and 11 are the final integration (W5, the Workspaces release PR). Every payload below is copied from a real response captured against the running app by `scripts/capture_workspaces.py` (files in `docs/fe-captures/workspaces/`, listed by name next to each one). Placeholders: Pat, Ada, Quinn and the team names are the script's cast. Ids are those of that run: Pat's personal space is **2** ("My team"), Platform team **4**, Client Y **5**.

## 1. What a workspace is, in the FE's terms

A **workspace is a team**; a person's personal space is a workspace of one (`is_personal: true`, named "My team", shown "(personal)"). Everything the screens show (meetings, decisions, review, tasks, Ask answers, the bell) belongs to **one** workspace at a time. The tab names its workspace in the request header **`X-Team-Id`**. There is no "show everything": a request with no header acts on the person's **default workspace** (their only team, else their only ordinary team, else their personal one; the same one `GET /api/teams` marks `is_default`).

## 2. Which calls carry the header (`isTeamScoped`, `web/lib/api/client.ts`)

Every `/api/*` call EXCEPT the person's own: log in and out (`POST` and `DELETE /api/session`; `GET /api/session` is scoped), `/api/auth/*`, `/api/billing/*`, `/api/admin/*`, `/api/pilot`, `/api/waitlist`, `/api/signup*`, `/api/verify-email`, `/api/password/*`, `/api/mail/*`, `GET`/`POST /api/teams`, the invitation `preview` and `accept`, the profile settings (`name`, `email`, `language`, `time-zone`, `recording-ack`) and the calendar providers' `/callback`. Sending it to a route that does not read it is harmless. A team the person is not in is `404 not_found` "No such team." on the routes that read it (the web then returns the tab to its default workspace, `onTeamGone`).

## 3. The session names the workspace and the unread of the others

`GET /api/session  (header `X-Team-Id: 4`)` -> **200** (capture `06-session-x.json`; as Pat)

```json
{
  "authenticated": true,
  "csrf_token": "<csrf-B>",
  "user": {
    "email": "pat@example.test",
    "name": "Pat Example",
    "is_admin": false,
    "email_verified": true,
    "time_zone": null,
    "recording_acknowledged": false
  },
  "usage": {
    "used_seconds": 0,
    "cap_seconds": 18000,
    "state": null,
    "seconds_left": null,
    "warning": null,
    "can_record": null,
    "unlimited": null,
    "period_ends_at": null,
    "trial_ends_at": null
  },
  "unread_notifications": 1,
  "badges": {
    "review_open": 1,
    "tasks_new": 2
  },
  "active_workspace": {
    "id": 4,
    "name": "Platform team",
    "is_personal": false,
    "kind": "team"
  },
  "other_workspaces": [
    {
      "id": 2,
      "name": "My team",
      "is_personal": true,
      "kind": "team",
      "unread_notifications": 2
    },
    {
      "id": 5,
      "name": "Client Y",
      "is_personal": false,
      "kind": "team",
      "unread_notifications": 1
    }
  ],
  "multi_team": true
}
```

- `active_workspace` is the one named by the header (else the default). `badges` and `unread_notifications` count **that workspace only**.
- `other_workspaces` lists every other workspace the person is in with its `unread_notifications`: the switcher shows a dot and "(N unread)" for each one above zero.
- `multi_team` is always `true` now and need not be read.
- **Trap:** `GET /api/session` with a team the caller is not in is NOT an error (every page reads it first): it answers the default workspace. Every other route answers 404 for it.

No header, for someone in two ordinary teams (capture `08`), and a stale team (capture `09`, Quinn, who is not in X):

`GET /api/session  (no `X-Team-Id`)` -> **200** (capture `08-session-no-header.json`; as Pat)
(only the named fields shown; every value is verbatim)

```json
{
  "active_workspace": {
    "id": 2,
    "name": "My team",
    "is_personal": true,
    "kind": "team"
  },
  "unread_notifications": 2,
  "badges": {
    "review_open": 1,
    "tasks_new": 0
  }
}
```
`GET /api/session  (header `X-Team-Id: 4`)` -> **200** (capture `09-session-stale-team.json`; as Quinn)
(only the named fields shown; every value is verbatim)

```json
{
  "active_workspace": {
    "id": 5,
    "name": "Client Y",
    "is_personal": false,
    "kind": "team"
  },
  "other_workspaces": [
    {
      "id": 3,
      "name": "My team",
      "is_personal": true,
      "kind": "team",
      "unread_notifications": 0
    }
  ]
}
```

## 4. Opening a meeting by its id from another workspace

Detail routes authorise by **readability only**: the header never turns a readable meeting into a 404. The answer carries the meeting's workspace so the page can switch.

`GET /api/meetings/2  (header `X-Team-Id: 5`)` -> **200** (capture `27-meeting-from-another-workspace.json`; as Pat)
(only the named fields shown; every value is verbatim)

```json
{
  "id": 2,
  "title": "Pat shared to X",
  "workspace_team_id": 4,
  "workspace": {
    "id": 4,
    "name": "Platform team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": true,
  "team": {
    "id": 4,
    "name": "Platform team"
  }
}
```

**FE rule (done in `MeetingWorkspaceSync`):** if `workspace` is not null and is not the workspace this tab is on, store it as the tab's workspace (the switcher follows) and show the toast **"Switched to <workspace.name>"**. `workspace` is `null` only when the reader is not a member of that workspace (nothing to switch to). A meeting in the active workspace (capture `28`) names the same one: no toast. A meeting the person cannot read is 404 whatever the header says (capture `29`).

`GET /api/meetings/1  (header `X-Team-Id: 2`)` -> **200** (capture `28-meeting-in-active-workspace.json`; as Pat)
(only the named fields shown; every value is verbatim)

```json
{
  "id": 1,
  "workspace_team_id": 2,
  "workspace": {
    "id": 2,
    "name": "My team",
    "is_personal": true,
    "kind": "team"
  }
}
```
`GET /api/meetings/6  (header `X-Team-Id: 4`)` -> **404** (capture `29-meeting-not-readable.json`; as Pat)

```json
{
  "error": {
    "code": "not_found",
    "message": "No such meeting"
  }
}
```

## 5. Lists follow the header

`GET /api/meetings`, `/api/decisions`, `/api/review`, `/api/tasks`, `/api/notifications`, `/api/ask/scope` and the team routes show only the named workspace. Meetings of Pat in the three workspaces (captures `10`, `11`, `12`; the ids differ per workspace, no meeting appears in two):

- `10-meetings-personal.json`: [(1, 'Pat private')]
- `11-meetings-x.json`: [(3, 'Ada shared to X'), (2, 'Pat shared to X')]
- `12-meetings-y.json`: [(5, 'Quinn shared to Y'), (4, 'Pat shared to Y')]

A team the caller is not in (capture `14`):

`GET /api/meetings  (header `X-Team-Id: 99999`)` -> **404** (capture `14-meetings-team-not-mine.json`; as Pat)

```json
{
  "error": {
    "code": "not_found",
    "message": "No such team."
  }
}
```

**Trap (field nesting):** a meeting's `workspace_team_id` is at the top level of `GET /api/meetings/{id}`; the **list** items (`MeetingSummary`) do not carry it. Do not read it from a list.

## 6. Notifications

The bell lists and counts the **active workspace's** notifications; an hours or account notice (no meeting) is in the personal workspace. Reading all marks only the named workspace's.

`GET /api/notifications  (header `X-Team-Id: 4`)` -> **200** (capture `22-notifications-x.json`; as Pat)

```json
{
  "notifications": [
    {
      "id": 2,
      "kind": "meeting.ready",
      "severity": "info",
      "title": "Notes ready: pat_in_x",
      "body": "",
      "meeting_id": 2,
      "created_at": "2026-11-24T22:37:45.714160Z",
      "read_at": null
    }
  ],
  "has_more": false,
  "next_before_id": null
}
```
`POST /api/notifications/read-all  (header `X-Team-Id: 4`)` -> **200** (capture `37-notifications-read-all-x.json`; as Pat)

```json
{
  "unread_notifications": 0
}
```

After that read the session shows X at 0 and the other workspaces unchanged (capture `38`).

## 7. Ask

`POST /api/ask` and `GET /api/ask/scope` search only the active workspace's readable meetings, decisions and tasks. Counts per workspace (captures `30`, `31`, `32`):

- `30-ask-scope-personal.json`: `{"meetings": 1, "decisions": 1, "tasks": 0}`
- `31-ask-scope-x.json`: `{"meetings": 2, "decisions": 2, "tasks": 0}`
- `32-ask-scope-y.json`: `{"meetings": 2, "decisions": 2, "tasks": 0}`

The tasks path (no model) in X (capture `33`):

`POST /api/ask  (header `X-Team-Id: 4`)` -> **200** (capture `33-ask-tasks-x.json`; as Pat)

```json
{
  "kind": "tasks",
  "lead": "You have 2 open tasks assigned to you.",
  "points": [
    {
      "text": "Order the cake (to do)",
      "cites": []
    },
    {
      "text": "Book the room (to do)",
      "cites": []
    }
  ]
}
```

The model answer shape (captures `35`, `36`) is **real route, fake model**: the sentence is the capture script's, the retrieval and cites are real.

## 8. UX consequences the FE must surface

- Opening a link to a meeting of another workspace switches the tab and **must** say "Switched to <name>" (never switch silently).
- The switcher **must** show that another workspace has unread notifications (dot + count in the option); otherwise a notice in a workspace the person is not looking at is missed.
- Switching a workspace reloads the page's data (the existing full page load).

## 9. Verification table

| Behaviour | Status |
|---|---|
| Session per workspace, `other_workspaces` unread, stale team falls back | verified live (captures 05 to 09, 38) |
| Meeting by id from another workspace answers its own workspace | verified live (27, 28, 29) |
| Lists, decisions, review, tasks, notifications, Ask scope per workspace | verified live (10 to 26, 30 to 34) |
| Read-all notifications per workspace | verified live (37, 38) |
| Ask model answers | route live, **model faked** (35, 36) |
| `POST /api/meetings` born in the active workspace | **not run live** (needs the bot provider); covered by `tests/test_workspace_*` |
| Toast and switcher dots in a browser | looked at in a real browser at 1280 and 390 px against the real backend (not the live site) |


## 10. Drafts, recipes and the team brief per workspace (the recipes release meets workspaces)

Added in the final integration (W5). Captured by `scripts/capture_workspaces_final.py` into `docs/fe-captures/workspaces-final/` (32 files, listed by number below). Cast, as in that script: **Ada** owns the team **Platform team** (id **4**) on the 20-hour plan; **Pat** is a member of it on Free; **Quinn** is a stranger. Pat's personal workspace is **2**. The drafts were written straight into the scratch database as finished (no model call); a draft Pat asks for stays `writing` because the draft worker is not running in the capture (see the table at the end).

### 10.1 The rule

Every draft, recipe and brief call carries `X-Team-Id` (the web already sends it on every `/api/*` call but the person's own ones, section 2). What each answers for the **active workspace**:

| Call | What the workspace changes |
|---|---|
| `GET /api/documents` (no `meeting_id`) | Your own drafts **made in** that workspace. `?shared=true`: drafts teammates shared **with that team**. Both: the two together. |
| `GET /api/documents?meeting_id=N` | **Not narrowed**: the drafts made from meeting N (the meeting page asks this), in any workspace, still only ones the caller may read. |
| `GET /api/documents/{id}` and every write on one draft | **Ignores** the header: authorised by who may read or edit that draft. |
| `POST /api/documents/{id}/share` | Shares with the team the draft was **made in**, whatever header is sent. |
| `GET /api/recipes`, `POST/PUT/DELETE /api/recipes` | The starters, the person's own recipes, and **that workspace's** recipes. |
| `GET/PUT /api/briefs`, `POST /api/briefs/import` | That workspace's brief. Members read; owners and admins write. |
| `POST /api/recipes/picker/resolve` | A date range, project or sprint is read **inside that workspace** (the Meetings list's rule). |
| `POST /api/documents` | A draft is filed in the workspace its **meetings live in**: the header's workspace when any chosen meeting is filed there (the other chosen meetings are left out and counted in `left_out_count`); otherwise the one workspace they all live in, when the caller belongs to it (a meeting opened from another workspace is never a 404); several workspaces and none of them the header's: `404 not_found`. That workspace's brief and team recipes are used, and `team` names it. Send the header of the workspace the meeting is in (the Regenerate button sends the draft's own `team.id`). |

A team the person is not in is `404 not_found` on every call that reads the header (`{"error": {"code": "not_found", "message": "No such team."}}`), and the same for an ex-member.

### 10.2 The drafts list (captures 07, 08, 09, 10, 11)

`GET /api/documents` with `X-Team-Id: 4` as Ada (capture 07). Ada's other draft, made in her personal workspace, is **not** in it; with her personal workspace's id the same call lists only that one (capture 08). No header gave X's list too (09: Ada is in her personal workspace and in one ordinary team, so her default is that team).

```json
{
  "documents": [
    {
      "id": 1,
      "title": "Platform follow-up",
      "output_type": "document",
      "recipe_key": "follow_up_email",
      "recipe_id": null,
      "status": "ready",
      "edited": false,
      "meeting_ids": [
        1
      ],
      "created_at": "2026-11-25T13:32:40.912958Z",
      "updated_at": "2026-11-25T13:32:40.912958Z",
      "access": "owner",
      "owner_name": null,
      "shared_with": [],
      "team": {
        "id": 4,
        "name": "Platform team"
      }
    }
  ]
}
```

**Trap: `team` is the creator's view.** It is `null` for a reader of a shared draft (capture 14 below), because the team a draft was made in is the creator's to know. Read it only when `access` is `"owner"`.

### 10.3 Sharing and reading a shared draft (captures 12, 13, 14, 15, 16, 17)

`POST /api/documents/1/share` as Ada with her **personal** workspace as the header (capture 12): it still shares with Platform team, because that is where the draft was made. Excerpt (the body is the whole `DocumentOut`; fields trimmed here are `blocks`, `checks`, dates and the rest):

```json
{
  "id": 1,
  "title": "Platform follow-up",
  "status": "ready",
  "access": "owner",
  "can_edit": true,
  "shared_with": [
    {
      "id": 4,
      "name": "Platform team"
    }
  ],
  "team": {
    "id": 4,
    "name": "Platform team"
  },
  "share_blocked": null
}
```

A draft made in the personal workspace cannot be shared: `409` (capture 13)

```json
{
  "error": {
    "code": "personal_team",
    "message": "This draft was made in your own space. Make it in a team workspace to share it with that team."
  }
}
```

Pat, in Platform team, lists what teammates shared with it (capture 14). `access` is `shared`, the creator's name is shown, `team` and `shared_with` are empty for a reader:

```json
{
  "documents": [
    {
      "id": 1,
      "title": "Platform follow-up",
      "output_type": "document",
      "recipe_key": "follow_up_email",
      "recipe_id": null,
      "status": "ready",
      "edited": false,
      "meeting_ids": [
        1
      ],
      "created_at": "2026-11-25T13:32:40.912958Z",
      "updated_at": "2026-11-25T13:32:40.912958Z",
      "access": "shared",
      "owner_name": "Ada Example",
      "shared_with": [],
      "team": null
    }
  ]
}
```

The same call in Pat's personal workspace returns `{"documents": []}` (capture 15), and his own drafts in Platform team are `{"documents": []}` too (16). Opening the one draft by its id works from any workspace (17), because it is authorised by who may read it. After Pat is removed from the team, `GET /api/documents/1` is `404` `{"error": {"code": "not_found", "message": "No such document."}}` (31): access ends at once.

**UX the FE must surface.** A draft made while in a personal workspace has `share_blocked` set (a plain sentence); show it and disable Share. A draft shared with a team can be read by every member, **including one who cannot open the meeting it came from**: the Share dialog must say so (the existing dialog does).

### 10.4 Recipes and the brief (captures 18 to 23)

`GET /api/recipes` in Platform team (capture 18) returns 19 rows: the 18 starters and the team's own recipe. In Pat's personal workspace (19) only the starters. The team's recipe, verbatim; `can_edit` is false for Pat because he is a member:

```json
[
  {
    "id": 1,
    "key": null,
    "pack": null,
    "source": "team",
    "name": "Platform weekly recap",
    "instruction": "Write the recap the platform team sends on Friday.",
    "output_type": "document",
    "options": {},
    "scope": "one",
    "uses_brief": true,
    "can_edit": false,
    "updated_at": "2026-11-25T13:32:40.912958Z"
  }
]
```

A starter row looks like this (the long `instruction` and the `options` map are trimmed here; the capture has them whole):

```json
{
  "id": null,
  "key": "follow_up_email",
  "pack": "general",
  "source": "starter",
  "name": "Follow-up email",
  "output_type": "email",
  "scope": "one",
  "uses_brief": true,
  "can_edit": false,
  "updated_at": null
}
```

The envelope also has `team` (the active workspace as `{id, name, is_personal, can_manage}`). The brief (capture 20, as Pat):

```json
{
  "team": {
    "id": 4,
    "name": "Platform team",
    "is_personal": false,
    "can_manage": false
  },
  "text": "Our prices: audit 50,000 naira, retainer 120,000 naira.",
  "max_chars": 12000,
  "updated_at": "2026-11-25T13:32:40.912958Z",
  "updated_by": null
}
```

A member writing it: `403` `{"error": {"code": "team_forbidden", "message": "Only an owner or admin of the team can do that."}}` (capture 21). An owner may (22). Pat's personal workspace has a brief of its own, empty: `"text": ""`, `"updated_at": null` (23).

### 10.5 The meeting picker (captures 24, 25)

`POST /api/recipes/picker/resolve` with `{"from_day": "2020-01-01", "to_day": "2099-12-31"}`. In Platform team Pat is offered the team's meeting (capture 24); in his personal workspace only his own call (25). Capture 24 whole:

```json
{
  "meetings": [
    {
      "id": 1,
      "title": "Platform planning call",
      "day": "2026-11-25"
    }
  ],
  "left_out_count": 0,
  "left_out_message": null,
  "capped": false,
  "max_meetings": 12
}
```


### 10.6 Making a draft: the plan gate follows the workspace the meetings live in (captures 26, 27, 28)

A member on Free may **make** (and Ask in) a workspace whose **owner** has a plan, from that workspace's meetings, within the daily limits. The gate looks at the workspace the draft is made in (above, the workspace its meetings live in): if the caller belongs to it and its owner has a live plan, it passes; otherwise it is the caller's own plan. Trial or pilot grants of the owner do **not** cover members. Meetings of a personal workspace are never covered by someone else's plan.

Pat (Free), meeting 1 (in Platform team, whose owner has a plan): accepted, `202`. This is the whole response:

```json
{
  "id": 3,
  "title": "Follow-up email",
  "output_type": "email",
  "recipe_key": "follow_up_email",
  "recipe_id": null,
  "status": "writing",
  "edited": false,
  "meeting_ids": [
    1
  ],
  "created_at": "2026-11-25T13:32:41.716462Z",
  "updated_at": "2026-11-25T13:32:41.716462Z",
  "access": "owner",
  "owner_name": null,
  "shared_with": [],
  "team": {
    "id": 4,
    "name": "Platform team"
  },
  "blocks": [],
  "checks": {
    "blanks": [],
    "flags": []
  },
  "stale": false,
  "sources_available": true,
  "left_out_count": 0,
  "failure_code": null,
  "failure_message": null,
  "failure_detail": null,
  "options": {},
  "use_brief": true,
  "can_edit": true,
  "share_blocked": null,
  "left_out_message": null
}
```

Pat's own meeting in his own workspace: `403` (capture 27)

```json
{
  "error": {
    "code": "plan_inactive",
    "message": "Making documents needs an active plan or trial. You can still read, search and export your notes, and use your tasks and decisions."
  }
}
```

After Ada's plan lapsed, the first request is refused the same way (capture 28); once she is active again it passes. **The page must say the reason**, not just "failed": use `error.message` as it is.

### 10.7 What leaving does (captures 29 to 32)

Removing Pat (`DELETE /api/team/members/2` as Ada: `204`, capture 29) ends, at once: `GET /api/documents?shared=true` with the team's header is `404 not_found` "No such team." (30), `GET /api/documents/1` is `404 not_found` "No such document." (31), `GET /api/recipes` with the team's header is `404` (32). The web handles the first through `onTeamGone` (back to the default workspace with a notice).

## 11. The rest of the workspaces release

This guide is the entry point. The other slices have their own guides, each verified against captures of the same kind:

| Area | Guide | Captures |
|---|---|---|
| Templates, vocabulary, per-workspace settings, "keep private", the share default | `docs/fe-integration-guide-workspaces-settings.md` | `docs/fe-captures/workspaces/settings-*.json` |
| Calendar per workspace, arbitration, Upcoming "recorded in", recurring per workspace | `docs/fe-integration-guide-workspaces-calendar.md` | `docs/fe-captures/workspaces/calendar/` |
| Owned-workspace limit, create, delete, leave, classes, the gate rule for Ask | `docs/fe-integration-guide-workspaces-lifecycle.md` | `docs/fe-captures/workspaces-lifecycle/` |

### Things the page must do that no single response shows

- **A notification follows its meeting's workspace.** After a meeting is shared, moved, moved back or its recorder leaves, `GET /api/notifications` in the new workspace lists the note and the old workspace's list and unread dot lose it (the session's `unread_notifications` and `other_workspaces[].unread_notifications` follow). A person who left a workspace has the notes about it in their personal workspace. The page needs no change; do not cache the bell across a share or a leave. **Not captured live** (the behaviour is covered by `tests/test_workspace_review_fixes.py`; the shapes are those of section 6).

- **After the release is deployed, every account has a personal workspace and every old meeting is in one workspace.** Nothing the person could read before is hidden and nothing was shared: the existing `shared_team_id` stays as it was (rehearsed on a copy of production-shaped data, `docs/fe-captures/workspaces-cutover/cutover-rehearsal.txt`). A person who used two teams will find them as two workspaces; their **calendar connection, templates and vocabulary** moved to their default workspace (the one they already saw their meetings in) and were copied once.
- **The header is required context.** The web must send `X-Team-Id` on every call that is not the person's own (section 2); a missing header is the default workspace, never "everything". A call that forgets it silently shows the default workspace.
- **Personal recipes are not per workspace.** A recipe a person wrote for themselves (`source: "personal"`) appears in every workspace of theirs; only team recipes and the brief change. Do not label them with a workspace.

## 12. Verification table (sections 10 and 11)

| Behaviour | Status |
|---|---|
| Drafts list per workspace; own, shared, both; header ignored with `meeting_id` | verified live (captures 07 to 11, 14 to 16) |
| Share goes to the draft's own team; personal draft 409; shared draft readable by id from any workspace | verified live (12, 13, 17) |
| Recipes library, brief, brief write refusal per workspace | verified live (18 to 23) |
| Meeting picker per workspace | verified live (24, 25) |
| Make accepted for a free member on a paid owner's workspace; refused for own meeting and after a lapse | verified live (26 to 28) |
| Removal ends access to shared drafts, recipes and the team at once | verified live (29 to 32) |
| A draft actually **written** by the model for such a member | **not run live**: the capture has no model and no draft worker; the worker is the recipes release's, covered by `tests/test_recipe_jobs.py` |
| Personal recipes shown in every workspace | by design, stated from the code (`app/api_recipe_library.py` lists personal rows for the person whatever the header); no capture of it |
| Notifications re-filed after share, move and leave | **not run live**: covered by `tests/test_workspace_review_fixes.py`; the list and session shapes are the verified ones of section 6 |
| Cutover on production-shaped data | rehearsed on a scratch database (`docs/fe-captures/workspaces-cutover/cutover-rehearsal.txt`); not run on the real server |

## 13. Why a meeting is shared: `shared_by_auto_share` (the saved auto-share rule)

**What it is, in the FE's terms.** A person can save "Share my new meetings with <team>" (Settings; `PUT /api/settings/auto-share`, guide `docs/fe-integration-guide-teams.md` section 12). The rule also publishes a meeting recorded in the person's **Personal** workspace: when its notes are first written it is shared with the team and **filed in the team's workspace** (it leaves Personal). People assume Personal means private, so the meeting page says why it is shared. `GET /api/meetings/{id}` (and the share, unshare, move and move-back answers, which return the same detail) gained one field. It is additive: older clients ignore it. No other endpoint changed. Captures: `docs/fe-captures/workspaces/auto-share-NN-*.json` (`scripts/capture_auto_share_label.py`).

### The field

`shared_by_auto_share: boolean`, always present on the meeting detail, **true only when all of these hold**: the reader is the one who recorded the meeting, it is shared with a team right now, and the rule is what shared it. It is **false** for a teammate reading the same meeting, for a private meeting, for a meeting shared by hand (the Share button, even if a rule is saved), for a meeting born shared by its workspace's own default, and for every meeting that was shared before this change (the server did not record why; nothing is guessed). It is on the **detail only**: the rows of `GET /api/meetings` do not carry it (capture 13).

**Field-nesting trap:** it is a top-level field of the detail, next to `shared_with_team` and `team`. It is not inside `team`. Do not infer it from `workspace.is_personal` (a rule-shared meeting is filed in the team's workspace, so `workspace` is the team's: capture 11).

### Real responses (the detail trimmed to the sharing fields; every shown value is verbatim)

Before the notes are written (capture 10: Pat's meeting in her Personal workspace, rule saved as team 4 in capture 08, `{"team_id": 4}`):

```json
{
  "id": 1,
  "status": "bot_sent",
  "workspace_team_id": 2,
  "workspace": {
    "id": 2,
    "name": "My team",
    "is_personal": true,
    "kind": "team"
  },
  "shared_with_team": false,
  "can_share": true,
  "shared_by": null,
  "team": null,
  "owned_by_team": false,
  "shared_by_auto_share": false
}
```

After the notes are written and the rule ran, as the **recorder** (capture 11). Note `workspace` is now the team's:

```json
{
  "id": 1,
  "status": "ready",
  "workspace_team_id": 4,
  "workspace": {
    "id": 4,
    "name": "Platform team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": true,
  "can_share": true,
  "shared_by": null,
  "team": {
    "id": 4,
    "name": "Platform team"
  },
  "owned_by_team": false,
  "shared_by_auto_share": true
}
```

The same meeting read by a **teammate** (capture 12): the flag is false for them.

```json
{
  "id": 1,
  "status": "ready",
  "workspace_team_id": 4,
  "workspace": {
    "id": 4,
    "name": "Platform team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": true,
  "can_share": false,
  "shared_by": "Pat Example",
  "team": {
    "id": 4,
    "name": "Platform team"
  },
  "owned_by_team": false,
  "shared_by_auto_share": false
}
```

After the recorder presses Stop sharing (the existing `DELETE /api/meetings/{id}/share`, capture 14) and after she shares it again by hand (`POST /api/meetings/{id}/share` with `{"team_id": 4}`, capture 15): `shared_with_team` is false then true, and `shared_by_auto_share` is **false in both** (`False` and `False`): the person's own act replaced the rule's. A meeting born shared by its workspace (capture 17) is also false.

### UX consequences the FE must surface

- **Settings, "Share my new meetings with":** must say the choice also applies to meetings recorded in the Personal workspace, and that they move into the team's workspace.
- **Meeting page, team card:** when `shared_with_team && shared_by_auto_share`, say "Shared with <team.name> by your auto-share rule", keep the existing unshare button (it reads **Keep private** in a team workspace, **Stop sharing** on the Personal card; see section 14), and link to Settings to change the rule. Never show it to anyone but the recorder (the API already sends false to others).
- Stop sharing keeps the meeting where it is (still filed in the team's workspace, private to its recorder) and the rule never shares it again; that is the existing "keep private" behaviour (capture 14).

### Verification (section 13)

| Behaviour | Status |
|---|---|
| Rule shares a Personal meeting: flag true for recorder, false for teammate, workspace becomes the team's | verified live (captures 10 to 12) |
| Unshare and manual re-share clear the flag | verified live (14, 15) |
| Born shared by the workspace's default is not labelled | verified live (16, 17) |
| The notes step | **stood in for**: the capture writes a ready meeting and calls `teams.apply_share_default`, the one line the pipeline calls (`app/pipeline.py`); no model ran |
| Rule naming the workspace the meeting is recorded in; team deleted or left | by tests only (`tests/test_auto_share_label.py`), not captured |

## 14. A meeting recorded in a team workspace is shared by default (`kept_private`, the sharing card, the Share notes list)

**What it is, in the FE's terms.** A meeting recorded in a **team** workspace (pasted link, Send now or the calendar auto-join, by an owner, an admin or a plain member alike) is shared with that team from the moment it is made, so every member can read it with no step afterwards. The recorder's **Keep private** on the meeting page is the one exception for that meeting (it is the existing `DELETE /api/meetings/{id}/share`). A meeting recorded in the **Personal** workspace stays private. Migration `0067` switches the team default on for the teams made before the Workspaces release (their stored `share_new_meetings` was false, so their meetings were born private: the owner of such a team saw "private to me" with three members in it). The Team screen keeps the switch as an off switch.

### The one new field

`MeetingDetail.kept_private: bool` (additive, default false): true **for the recorder only**, after they pressed Keep private, until they share the meeting again. A teammate always gets false. A meeting that was merely never shared (personal workspace, or a team that turned sharing off) is also false: say "Private to you" and **do not** say "you kept it private".

### Real responses (trimmed to the sharing fields; every value is verbatim from `docs/fe-captures/team-meetings-shared/`)

Born in Luran Team (a team made before the release), recorded from the web by the owner (capture 11); the calendar path and the admin and member recorders give the same sharing fields (captures 12 to 20 and 24 to 32, all `shared_with_team: true`):

```json
{
  "id": 1,
  "status": "ready",
  "workspace_team_id": 5,
  "workspace": {
    "id": 5,
    "name": "Luran Team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": true,
  "can_share": true,
  "shared_by": null,
  "team": {
    "id": 5,
    "name": "Luran Team"
  },
  "owned_by_team": false,
  "shared_by_auto_share": false,
  "kept_private": false,
  "can_move": true
}
```

After the recorder presses Keep private (`DELETE /api/meetings/1/share`, answer 200, capture 35; read again in capture 36):

```json
{
  "id": 1,
  "status": "ready",
  "workspace_team_id": 5,
  "workspace": {
    "id": 5,
    "name": "Luran Team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": false,
  "can_share": true,
  "shared_by": null,
  "team": null,
  "owned_by_team": false,
  "shared_by_auto_share": false,
  "kept_private": true,
  "can_move": true
}
```

The same meeting read by an admin of the same team while it is kept private (capture 37) is **404**, body `{"error": {"code": "not_found", "message": "No such meeting"}}`: a private meeting is the recorder's alone.

Shared again by `POST /api/meetings/1/share` with `{"team_id": 5}` (capture 38), then read by a teammate (capture 39). The teammate has `can_share: false`, `can_move: false`, `kept_private: false`, and `shared_by` names the recorder:

```json
{
  "id": 1,
  "status": "ready",
  "workspace_team_id": 5,
  "workspace": {
    "id": 5,
    "name": "Luran Team",
    "is_personal": false,
    "kind": "team"
  },
  "shared_with_team": true,
  "can_share": false,
  "shared_by": "Ada Example",
  "team": {
    "id": 5,
    "name": "Luran Team"
  },
  "owned_by_team": false,
  "shared_by_auto_share": false,
  "kept_private": false,
  "can_move": false
}
```

### The Share notes list (no new endpoint)

The dialog lists the people of the meeting's own workspace from `GET /api/team/members` with `X-Team-Id: <meeting.workspace.id>` (the same call the Team screen uses; captures 41, 40). Any member, not only managers, may read it. Trimmed to the fields the dialog uses:

```json
[
  {
    "user_id": 1,
    "name": "Ada Example",
    "email": "owner@example.test",
    "role": "owner",
    "is_you": true,
    "aliases": []
  },
  {
    "user_id": 2,
    "name": "Pat Example",
    "email": "pat@example.test",
    "role": "admin",
    "is_you": false,
    "aliases": []
  },
  {
    "user_id": 3,
    "name": "Quinn Example",
    "email": "quinn@example.test",
    "role": "member",
    "is_you": false,
    "aliases": []
  }
]
```

A person who is not in that team gets **404**, body `{"error": {"code": "not_found", "message": "No such team."}}` (capture 42): never another team's people.

### UX consequences the FE must surface

- **Meeting page, sharing card, meeting in a team workspace** (`workspace.is_personal` false, recorder, `can_share`): if `shared_with_team`, the title is "Shared with <team.name>" and the button is **Keep private**; if not, the title is "Private to you", the sentence says whether the recorder kept it private (`kept_private`) or simply that nobody in <workspace.name> can see it yet, and the button is **Share with <workspace.name>** (`POST .../share` with `team_id = workspace.id`). Do not offer a team picker there: a meeting is shared with the team it lives in. The Personal workspace keeps the old "Share with a team" card.
- **Keep private is not undone silently.** It makes the meeting unreadable to the team at once and the tasks go back to the recorder (the existing unshare text stays under the button).
- **Share notes dialog:** when the meeting is shared with its workspace's team, list that team's other members (name and email, `is_you` excluded) with Select all and a field for someone outside the team; send to the ticked people only. When the meeting is private, list no one: the people named in the meeting and the outside-address field only.
- **Team screen switch** "Share everyone's new meetings with the team" (the person's own rule in Settings is now titled "Share my own new meetings with"; the card hint says which is which): the text says what On and Off mean for new meetings and that meetings already recorded do not change.
- **Meetings already recorded** and still private stay private (no migration touches a meeting): each recorder shares them from the page with one click (**Share with <team>**). A one-click "share all my private meetings" is not built.

### Verification (section 14)

| Behaviour | Status |
|---|---|
| Pre-release team (flag false) before the fix: every role, both creation paths, born private | verified live (reproduction run before the change; the same script after the change is captures 10 to 32) |
| After `0067`: every role and both creation paths are born shared; personal workspace private | verified live (captures 10 to 34, `table.json`) |
| Keep private, share again, teammate and admin views | verified live (35 to 39) |
| Members list for a member and for an outsider (404) | verified live (40 to 42) |
| The calendar auto-join | **stood in for**: `placement.place_bot` called with the exact request `join_runner._place` builds; no calendar, no scheduler |
| The bot and the notes | **stood in for**: a stand-in bot provider; the notes step writes a ready meeting; no model, no mail |
| What the Share dialog actually sends, the card wording | by web tests only (`web/tests/share-dialog.test.tsx`, `web/tests/meeting-team-card.test.tsx`), fed the captures above |
| The migration on the real server's data | **not run on the real server**; rehearsed on a scratch database (1 team of 3 changed in the rehearsal) |

## 15. Default templates: every workspace has the four, and a meeting never needs a template named

*Added 2026-11-30 (fix for the owner's report: Luran Team's Templates list was empty and a meeting started there never got its bot). Every response below is copied from `docs/fe-captures/workspaces/default-templates-NN-*.json`, captured against the running app by `scripts/capture_workspace_default_templates.py`.*

### 15.1 The rule, in the FE's terms

Every workspace (personal, team, class) has the four standard templates: Client call, General, Interview, Team update (the list is sorted by name; the workspace's *default* is the oldest one, "General"). Anyone who may write a workspace's templates can add more. A workspace's template list is **never empty**, and starting a meeting never fails because the workspace has none.

| Call | What changed |
|---|---|
| `GET /api/templates` | A workspace that has no live template is given the four first, then answers (capture 05, 07). The first call after the fix is therefore a write on the server; the FE sees nothing different. Listed again: the same four, nothing added twice (capture 06). |
| `POST /api/meetings` | `template_id` is now **optional** (omitted or `null`): the notes use the workspace's default template (the person's own calendar-template choice for that workspace, else its oldest). Before, a missing or empty-list `template_id` was 422 `validation_error` or, with `0`, 400 `template_required`. |
| `POST /api/meetings` with a template of another workspace | **Unchanged**: 400 `template_required`. A template of the **same** workspace that was deleted since (a stale tab) is not an error any more: the workspace's default is used (by test, `tests/test_workspace_default_templates.py`; not captured). |
| `DELETE /api/templates/{id}` on the last live template | **Unchanged**: 409 `last_template`. |

### 15.2 Real responses

`GET /api/templates` with `X-Team-Id: 3` for "Luran Team", which had **no template rows** (capture 05, status 200; two of the four shown, the others have the same shape):

```json
{
  "templates": [
    {
      "id": 10,
      "name": "Client call",
      "instructions": "Focus on what the client asked for, commitments made, deadlines, concerns raised, and next steps. Group action items by who owns them."
    },
    {
      "id": 9,
      "name": "General",
      "instructions": "Write a summary, key points, decisions, action items with owners, and open questions."
    }
  ]
}
```

`POST /api/meetings` in a workspace with no template rows, body {"url": "https://meet.google.com/aaa-bbbb-ccc"} (capture 08, status 201; trimmed to the fields that matter, every value verbatim):

```json
{
  "id": 1,
  "status": "bot_sent",
  "template_id": 13,
  "template_name": "General",
  "workspace_team_id": 4,
  "workspace": {
    "id": 4,
    "name": "Second team",
    "is_personal": false,
    "kind": "team"
  }
}
```

The same with `"template_id": null` (capture 12): status 201.

A template of another workspace (capture 11, status 400):

```json
{
  "error": {
    "code": "template_required",
    "message": "Choose a template for the notes."
  }
}
```

Deleting the last template (capture 17, status 409):

```json
{
  "error": {
    "code": "last_template",
    "message": "Keep at least one template. Add another one first, then delete this."
  }
}
```

### 15.3 What the FE must do

- **New meeting form:** when the template list is empty (not expected any more), send **no** `template_id`. Never send `Number("")` = `0`: that is 400 `template_required` ("Choose a template for the notes."), which is what the person saw on 2026-11-30. `web/components/app/new-meeting-form.tsx` does this.
- **Templates screen:** never present "copy from your personal workspace" as the way to get templates. The four are already there. "Copy from my personal workspace" stays as an optional extra button for owners and admins of a team workspace. An empty list (not expected) says to reload and offers Add template.
- **Vocabulary:** may legitimately be empty ("0 terms" plus the add field); its "Copy from my personal workspace" button is optional too. Unchanged.
- A person who deleted down to one template gets 409 `last_template`: show its `message` as it is.

### 15.4 Verification table (section 15)

| Behaviour | Status |
|---|---|
| Empty workspace lists the four, member sees them too, second list adds nothing | verified live (captures 05 to 07) |
| Meeting started in an empty workspace with no `template_id` / `null` gets the default (General) | verified live (08, 09, 12); the bot host is a stand-in (`FakeBotHost`), no real bot was sent |
| Foreign template refused, last template cannot be deleted | verified live (11, 17) |
| Calendar auto-join and Send now in an empty workspace | by tests only (`tests/test_join_runner.py`, `tests/test_send_now.py`, `tests/test_workspace_default_templates.py`), not captured over HTTP: they need a connected calendar |
| Migration 0068 on production-shaped data | rehearsed (`scripts/rehearse_workspaces_cutover.py`: 7 empty workspaces seeded, no existing row changed); not run on the real server |
| The web screens (new-meeting form, Templates empty note) | vitest cases written; not run locally (no `node_modules` here), CI runs them; not looked at in a browser |
