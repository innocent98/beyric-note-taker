"""Every workspace has the four default templates (seed only)

Production's team workspaces came out of the workspaces cutover (0062) with NO templates: the
templates a person had stayed in their personal workspace, and a team made before the cutover got
none. On 2026-11-30 the owner opened his team workspace, found the Templates list empty, and a
meeting he started there never got its bot. The rule now: the four default templates are part of
every workspace.

This seeds the four defaults (the same text as `accounts.DEFAULT_TEMPLATES` and migration 0001's
list, copied here because a migration never imports the app) into EVERY team that has no live
template, owned by the team's owner. A team that has a template, even one, is not touched; a team
whose templates were all deleted counts as empty (a deleted row is never listed or chosen). Nothing
else changes: no meeting, setting or existing template is read or written. Idempotent: it only
adds a name that is not already live in the team (the unique index `uq_templates_team_name`), so
running it again, or racing the app's own runtime seeding, adds nothing twice.

Downgrade does nothing, on purpose. The rows are ordinary templates, valid under 0067, and there is
no mark telling a seeded one from one a person made or kept (a person may already have edited it or
written meetings with it); deleting by name could erase real work. The upgrade runs again cleanly.

Revision ID: 0068
Revises: 0067
"""

import sqlalchemy as sa
from alembic import op

revision = "0068"
down_revision = "0067"
branch_labels = None
depends_on = None

# (name, instructions): kept equal to `app.accounts.DEFAULT_TEMPLATES` by a test.
DEFAULTS = [
    (
        "General",
        "Write a summary, key points, decisions, action items with owners, and open questions.",
    ),
    (
        "Client call",
        "Focus on what the client asked for, commitments made, deadlines, concerns raised, "
        "and next steps. Group action items by who owns them.",
    ),
    (
        "Team update",
        "Group by person or workstream: progress, blockers, and what is planned next. "
        "List decisions and action items at the end.",
    ),
    (
        "Interview",
        "Summarise the candidate's background, strengths, concerns, notable answers, "
        "and any follow-up questions. Do not give a hire or no-hire verdict.",
    ),
]


def upgrade() -> None:
    values = ", ".join(
        f"(cast(:n{i} as varchar), cast(:t{i} as text), {i})" for i in range(len(DEFAULTS))
    )
    params = {}
    for i, (name, instructions) in enumerate(DEFAULTS):
        params[f"n{i}"], params[f"t{i}"] = name, instructions
    op.get_bind().execute(
        sa.text(
            "insert into templates (owner_user_id, team_id, name, instructions) "
            "select tm.owner_user_id, tm.id, d.name, d.instructions "
            f"from teams tm cross join (values {values}) as d(name, instructions, ord) "
            "where not exists (select 1 from templates x "
            "where x.team_id = tm.id and x.deleted_at is null) "
            "order by tm.id, d.ord "
            "on conflict (team_id, name) where deleted_at is null do nothing"
        ),
        params,
    )


def downgrade() -> None:
    """Nothing to undo: see the module text."""
