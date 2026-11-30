"""Migration 0068: team workspaces share new meetings by default, including the ones made before
the Workspaces release (their stored `share_new_meetings` was the old default, false).

Runs the real migration on the scratch database, on rows shaped like production's.
"""

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from tests import test_migrations as migrations
from tests.test_workspaces_migration import member, one, team, user

alembic_config = migrations.alembic_config
owner_env = migrations.owner_env
scratch_url = migrations.scratch_url


def flag(conn, team_id):
    return one(conn, "select share_new_meetings from teams where id = :t", t=team_id)


def test_0068_is_an_ancestor_of_the_only_head(scratch_url):
    script = ScriptDirectory.from_config(alembic_config(scratch_url))
    heads = script.get_heads()
    assert len(heads) == 1
    assert "0068" in {rev.revision for rev in script.walk_revisions(base="base", head=heads[0])}


def test_0068_turns_sharing_on_for_every_team_workspace_and_leaves_personal_ones_alone(scratch_url):
    cfg = alembic_config(scratch_url)
    command.upgrade(cfg, "0066")
    engine = create_engine(scratch_url)
    with engine.begin() as conn:
        ada, bob = (user(conn, f"{n}@example.test") for n in ("ada", "bob"))
        home_ada = team(conn, ada, "Ada", personal=True)
        home_bob = team(conn, bob, "Bob", personal=True)
        stale = team(conn, ada, "Luran Team")  # made before the release: stored false
        on = team(conn, ada, "Class Team")
        conn.execute(text("update teams set share_new_meetings = true where id = :t"), {"t": on})
        member(conn, stale, bob)
        meeting = one(
            conn,
            "insert into meetings (owner_user_id, url, platform, native_id, template_id, "
            "workspace_team_id) values (:o, 'https://meet.example.test/x', 'google_meet', "
            "'abc-defg-hij', (select min(id) from templates), :w) returning id",
            o=ada,
            w=stale,
        )
        assert [flag(conn, t) for t in (home_ada, home_bob, stale, on)] == [
            False,
            False,
            False,
            True,
        ]

    command.upgrade(cfg, "0068")
    with engine.connect() as conn:
        assert flag(conn, stale) is True
        assert flag(conn, on) is True
        assert flag(conn, home_ada) is False  # a personal workspace never shares
        assert flag(conn, home_bob) is False
        # no meeting already made is touched: only the default for the next one changes
        row = conn.execute(
            text("select shared_team_id, kept_private from meetings where id = :m"), {"m": meeting}
        ).one()
        assert tuple(row) == (None, False)

    command.downgrade(cfg, "0066")  # nothing to undo: the stored flags stay
    with engine.connect() as conn:
        assert flag(conn, stale) is True
    command.upgrade(cfg, "head")
    engine.dispose()
