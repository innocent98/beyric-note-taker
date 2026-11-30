"""Migration 0067: the four default templates in every workspace that has none (seed only).

Runs the real migration on the scratch database, on a seeded dataset: a team with none (what
production's Luran Team was after the cutover), a personal workspace with its own, a team with one
custom template, a team whose only template was deleted, and a team that is already complete. The
downgrade does nothing by design and the upgrade runs again without adding anything.
"""

from alembic import command
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, text

from app import accounts
from tests import test_migrations as migrations
from tests.test_workspaces_migration import member, one, team, user

alembic_config = migrations.alembic_config
owner_env = migrations.owner_env
scratch_url = migrations.scratch_url

DEFAULT_NAMES = sorted(name for name, _ in accounts.DEFAULT_TEMPLATES)


def test_0067_follows_0066_and_is_an_ancestor_of_the_only_head(scratch_url):
    script = ScriptDirectory.from_config(alembic_config(scratch_url))
    heads = script.get_heads()
    assert len(heads) == 1
    assert script.get_revision("0067").down_revision == "0066"
    assert "0067" in {rev.revision for rev in script.walk_revisions(base="base", head=heads[0])}


def live_names(conn, team_id) -> list[str]:
    return sorted(
        r[0]
        for r in conn.execute(
            text("select name from templates where team_id = :t and deleted_at is null"),
            {"t": team_id},
        )
    )


def snapshot(conn):
    return conn.execute(
        text("select id, team_id, name, instructions, deleted_at from templates order by id")
    ).all()


def test_0067_seeds_only_the_workspaces_with_no_template_and_changes_nothing_else(scratch_url):
    cfg = alembic_config(scratch_url)
    command.upgrade(cfg, "0066")
    engine = create_engine(scratch_url)
    with engine.begin() as conn:
        ada, bob = user(conn, "ada@example.test"), user(conn, "bob@example.test")
        home_a = team(conn, ada, "Ada", personal=True)
        home_b = team(conn, bob, "Bob", personal=True)  # a personal workspace with none either
        empty = team(conn, ada, "Luran Team")  # the production case
        custom = team(conn, ada, "Custom")
        retired = team(conn, ada, "Retired")
        complete = team(conn, bob, "Complete")
        member(conn, empty, bob)
        for team_id, name, deleted in (
            (home_a, "Mine", False),
            (custom, "Board", False),
            (retired, "Old", True),
        ):
            conn.execute(
                text(
                    "insert into templates (owner_user_id, team_id, name, instructions, deleted_at)"
                    " values (:o, :t, :n, 'x', case when :d then now() end)"
                ),
                {"o": ada, "t": team_id, "n": name, "d": deleted},
            )
        for name, instructions in accounts.DEFAULT_TEMPLATES:
            conn.execute(
                text(
                    "insert into templates (owner_user_id, team_id, name, instructions) "
                    "values (:o, :t, :n, :i)"
                ),
                {"o": bob, "t": complete, "n": name, "i": instructions},
            )
        meetings_before = one(conn, "select count(*) from meetings")
        before = snapshot(conn)

    command.upgrade(cfg, "0067")

    with engine.connect() as conn:
        after = snapshot(conn)
        assert [row for row in after if row in before] == before  # no existing row changed
        assert live_names(conn, empty) == DEFAULT_NAMES
        assert live_names(conn, home_b) == DEFAULT_NAMES
        assert live_names(conn, retired) == DEFAULT_NAMES  # its only template was deleted
        assert live_names(conn, custom) == ["Board"]  # one of its own: left alone
        assert live_names(conn, home_a) == ["Mine"]
        assert live_names(conn, complete) == DEFAULT_NAMES  # already had them: no duplicates
        # owned by the team's owner, with the shipped wording
        owners = {
            r[0]
            for r in conn.execute(
                text("select owner_user_id from templates where team_id = :t"), {"t": empty}
            )
        }
        assert owners == {ada}
        text_of = dict(
            conn.execute(
                text("select name, instructions from templates where team_id = :t"), {"t": empty}
            ).all()
        )
        assert text_of == dict(accounts.DEFAULT_TEMPLATES)
        assert one(conn, "select count(*) from meetings") == meetings_before
        seeded = after[len(before) :]
        assert len(seeded) == 4 * 3  # three workspaces were empty

    # downgrade is a deliberate no-op; upgrading again adds nothing
    command.downgrade(cfg, "0066")
    with engine.connect() as conn:
        assert snapshot(conn) == after
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert snapshot(conn) == after
    engine.dispose()
