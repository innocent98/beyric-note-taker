"""Team workspaces share new meetings by default, including the ones made before the release

Decision D4 (workspaces design): a meeting recorded in a team workspace is shared with that team by
default; "keep private" is the per-meeting exception. New teams were made with
`teams.share_new_meetings` true, but migration 0063 let each existing team keep the value it had,
and until the Workspaces release the column default was false: so every team made before then is
stored false, and its members' meetings were born private. The owner of one of those teams saw
"private to me" on a meeting held in it, with three members in the team.

This sets the flag true for every non-personal team (a personal workspace never shares: the
birth rule ignores the flag there and it stays false). The flag stays what it is: an off switch an
owner or admin can press on the Team screen.

Honest limit: the database does not record WHY a flag is false, so a team whose owner switched it
off on purpose after the release is switched back on too (accepted by the owner: production has two
team workspaces, both his). The Team screen shows the switch; they press it again.

No meeting that already has notes is touched. One still being processed when this is deployed (its
notes are not written yet) gets shared by `teams.apply_share_default` when its notes land, if its
recorder is an owner or admin of a team switched on here.

No meeting is touched: only the default for meetings made from now on changes. Meetings already
recorded and still private stay private (the recorder shares each from its page).

Downgrade does nothing: the previous values are not kept and cannot be told apart.

Revision ID: 0067
Revises: 0066
"""

from alembic import op

revision = "0067"
down_revision = "0066"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "UPDATE teams SET share_new_meetings = true "
        "WHERE NOT is_personal AND NOT share_new_meetings"
    )


def downgrade() -> None:
    pass
