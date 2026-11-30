"""Every workspace has the four default templates, and nothing waits on a missing one (2026-11-30).

The failure this guards: the owner's existing team workspace (Luran Team) came out of the
workspaces cutover with NO templates (they stayed in his personal workspace). The Templates list
was empty, the web send-bot call could not name a template, and a meeting he started there never
got its bot. The rules, as the owner put them: the four default templates are part of every
workspace; anyone may add more; a workspace never looks empty and never blocks recording.

Real Postgres, the real routes. A workspace is emptied by SQL here to be what production's was.
"""

# ruff: noqa: F811  (fixtures are imported by name and used as arguments)
from sqlalchemy import delete, select

from app import accounts, pipeline, services, teams
from app.models import Meeting, Team, TeamMember, Template, VocabularyTerm
from tests.test_api import (  # noqa: F401  (fixtures used by name)
    anon,
    anon_client,
    api,
    app,
    client,
    error_of,
    fake_bot,
    fake_openai,
    owner,
    ready,
    template,
)
from tests.test_team_visibility import sign_in
from tests.test_workspace_templates import ADA, PAT, call, cast  # noqa: F401

URL = "https://meet.google.com/abc-defg-hij"
DEFAULT_NAMES = sorted(name for name, _ in accounts.DEFAULT_TEMPLATES)


def live(session, team_id) -> list[Template]:
    session.expire_all()
    return list(
        session.scalars(
            select(Template)
            .where(Template.team_id == team_id, Template.deleted_at.is_(None))
            .order_by(Template.id)
        )
    )


def empty(session, team_id) -> None:
    """The workspace as the cutover left Luran Team: no template at all."""
    session.execute(delete(Template).where(Template.team_id == team_id))
    session.commit()
    assert live(session, team_id) == []


# ---- every creation path seeds the four defaults -------------------------------------------


def test_a_new_team_a_new_class_and_a_new_persons_personal_workspace_each_have_the_four(
    session, cast
):
    klass = teams.create_owned_team(session, cast.ada, "Year 9", kind="class")
    session.commit()
    for team_id in (cast.x.id, klass.id, cast.personal[cast.pat.id].id):
        assert [t.name for t in live(session, team_id)] == [
            n for n, _ in accounts.DEFAULT_TEMPLATES
        ]


def test_a_personal_workspace_made_again_has_the_four_once_its_templates_are_listed(
    app, session, cast
):
    """`ensure_personal_team` makes one when a person has none; it starts with no template and the
    first list (or placement) gives it the four."""
    pat = cast.pat
    personal = teams.personal_team(session, pat.id)
    session.execute(delete(Template).where(Template.team_id == personal.id))
    session.execute(delete(Meeting).where(Meeting.workspace_team_id == personal.id))
    session.execute(delete(VocabularyTerm).where(VocabularyTerm.team_id == personal.id))
    session.execute(delete(TeamMember).where(TeamMember.team_id == personal.id))
    session.execute(delete(Team).where(Team.id == personal.id))
    session.commit()
    made = teams.ensure_personal_team(session, pat)
    session.commit()
    assert live(session, made.id) == []
    listed = call(sign_in(app, PAT), "GET", "/api/templates", made)
    assert sorted(t["name"] for t in listed.json()["templates"]) == DEFAULT_NAMES


def test_seeding_changes_nothing_in_a_workspace_that_already_has_templates(session, cast):
    session.add(
        Template(owner_user_id=cast.ada.id, team_id=cast.x.id, name="Board", instructions="Votes.")
    )
    session.commit()
    before = [(t.id, t.name) for t in live(session, cast.x.id)]
    assert teams.ensure_default_templates(session, cast.x.id) == 0
    session.commit()
    assert [(t.id, t.name) for t in live(session, cast.x.id)] == before


def test_seeding_twice_adds_the_four_once(session, cast):
    empty(session, cast.x.id)
    assert teams.ensure_default_templates(session, cast.x.id) == 4
    assert teams.ensure_default_templates(session, cast.x.id) == 0
    session.commit()
    assert sorted(t.name for t in live(session, cast.x.id)) == DEFAULT_NAMES
    assert {t.owner_user_id for t in live(session, cast.x.id)} == {cast.ada.id}  # the team owner


# ---- the safety net: a workspace with none is never empty, never blocks ---------------------


def test_listing_an_empty_workspaces_templates_seeds_and_returns_the_four(app, session, cast):
    empty(session, cast.x.id)
    pat = sign_in(app, PAT)  # a plain member: the list works for them too
    listed = call(pat, "GET", "/api/templates", cast.x)
    assert listed.status_code == 200, listed.text
    assert sorted(t["name"] for t in listed.json()["templates"]) == DEFAULT_NAMES
    assert sorted(t.name for t in live(session, cast.x.id)) == DEFAULT_NAMES  # real rows now


def test_a_meeting_started_on_the_web_in_a_workspace_with_no_templates_gets_its_bot(
    app, session, cast, fake_bot
):
    empty(session, cast.x.id)
    pat = sign_in(app, PAT)
    made = call(pat, "POST", "/api/meetings", cast.x, {"url": URL})  # no template named
    assert made.status_code == 201, made.text
    assert len(fake_bot.sent) == 1
    meeting = session.get(Meeting, made.json()["id"])
    assert meeting.workspace_team_id == cast.x.id
    chosen = session.get(Template, meeting.template_id)
    assert chosen.team_id == cast.x.id and chosen.name == "General"


def test_naming_a_template_of_another_workspace_is_still_refused(app, session, cast, fake_bot):
    pat = sign_in(app, PAT)
    personal = live(session, cast.personal[cast.pat.id].id)[0]
    refused = call(pat, "POST", "/api/meetings", cast.x, {"url": URL, "template_id": personal.id})
    error_of(refused, 400, "template_required")
    assert fake_bot.sent == []


def test_a_calendar_join_in_a_workspace_with_no_templates_is_placed_with_a_default(session, cast):
    """`placement._resolve` (the runner and send-now both use it): no template at all in the
    workspace is a seeded default, never the `ValueError` that marked the join failed."""
    from app.placement import PlacementRequest, _resolve

    empty(session, cast.x.id)
    request = PlacementRequest(
        user_id=cast.ada.id,
        platform="google_meet",
        native_id="abc-defg-hij",
        meeting_url=URL,
        template_id=None,
        source="calendar",
        workspace_team_id=cast.x.id,
    )
    _user, template_id, workspace_id = _resolve(session, request)
    assert workspace_id == cast.x.id
    chosen = session.get(Template, template_id)
    assert chosen.team_id == cast.x.id and chosen.name == "General"
    assert sorted(t.name for t in live(session, cast.x.id)) == DEFAULT_NAMES


def test_a_calendar_join_naming_a_template_that_is_gone_falls_back_to_the_workspace(session, cast):
    from app.placement import PlacementRequest, _resolve

    empty(session, cast.x.id)
    request = PlacementRequest(
        user_id=cast.ada.id,
        platform="google_meet",
        native_id="abc-defg-hij",
        meeting_url=URL,
        template_id=999_999,  # the join row named a template that no longer exists
        source="calendar",
        workspace_team_id=cast.x.id,
    )
    _user, template_id, _ws = _resolve(session, request)
    assert session.get(Template, template_id).team_id == cast.x.id


def test_send_now_sees_a_template_in_an_empty_workspace(session, cast):
    from types import SimpleNamespace

    from app import send_now

    empty(session, cast.x.id)
    join = SimpleNamespace(user_id=cast.ada.id, team_id=cast.x.id)
    assert send_now._has_template(session, join) is True


def test_a_non_member_never_causes_a_workspace_to_be_seeded_for_them(session, cast):
    from app.placement import PlacementRequest, _resolve

    empty(session, cast.x.id)
    outsider = accounts_user(session, "outsider@example.test")
    request = PlacementRequest(
        user_id=outsider.id,
        platform="google_meet",
        native_id="abc-defg-hij",
        meeting_url=URL,
        template_id=None,
        source="calendar",
        workspace_team_id=cast.x.id,  # not theirs: it records into their own personal workspace
    )
    _user, _template_id, workspace_id = _resolve(session, request)
    assert workspace_id != cast.x.id
    assert live(session, cast.x.id) == []


def accounts_user(session, email):
    from tests.test_web import make_user

    user = make_user(session, email)
    accounts.create_user_defaults(session, user)
    return user


# ---- the notes step never meets a missing template ------------------------------------------
# `meetings.template_id` is NOT NULL and a plain foreign key: a meeting always names a template
# row and the row cannot be erased while it does (hence the soft delete). So the notes step cannot
# meet a missing one in practice; `pipeline.notes_template` is the net under it all the same.


def stub_meeting(cast, template_id):
    """A meeting that is not stored: `template_id` may point at nothing (the FK is not asked)."""
    return Meeting(
        owner_user_id=cast.ada.id,
        url=URL,
        platform="google_meet",
        native_id="abc-defg-hij",
        template_id=template_id,
        status="processing",
        step="notes",
        workspace_team_id=cast.x.id,
    )


def test_the_notes_step_uses_the_meetings_own_template_even_when_it_was_deleted(app, session, cast):
    doomed = live(session, cast.x.id)[1]
    call(sign_in(app, ADA), "DELETE", f"/api/templates/{doomed.id}", cast.x)
    assert pipeline.notes_template(session, stub_meeting(cast, doomed.id)).id == doomed.id


def test_the_notes_step_uses_the_workspaces_default_when_the_template_row_is_not_there(
    session, cast
):
    template = pipeline.notes_template(session, stub_meeting(cast, 999_999))
    assert template.team_id == cast.x.id


def test_the_notes_step_falls_back_to_the_built_in_default_with_no_template_anywhere(session, cast):
    empty(session, cast.x.id)
    template = pipeline.notes_template(session, stub_meeting(cast, 999_999))
    assert (template.name, template.instructions) == accounts.DEFAULT_TEMPLATES[0]


# ---- deleting templates ---------------------------------------------------------------------


def test_the_last_template_of_a_workspace_cannot_be_deleted(app, session, cast):
    ada = sign_in(app, ADA)
    rows = live(session, cast.x.id)
    for row in rows[:-1]:
        assert call(ada, "DELETE", f"/api/templates/{row.id}", cast.x).status_code == 204
    last = rows[-1]
    error_of(call(ada, "DELETE", f"/api/templates/{last.id}", cast.x), 409, "last_template")
    assert [t.id for t in live(session, cast.x.id)] == [last.id]


def test_a_meeting_keeps_its_notes_and_template_name_after_its_template_is_deleted(
    app, session, cast
):
    ada = sign_in(app, ADA)
    doomed = live(session, cast.x.id)[0]
    meeting = Meeting(
        owner_user_id=cast.ada.id,
        url=URL,
        platform="google_meet",
        native_id="abc-defg-hij",
        template_id=doomed.id,
        status="ready",
        step="done",
        notes="## Summary\nKept.",
        workspace_team_id=cast.x.id,
    )
    session.add(meeting)
    session.commit()
    assert call(ada, "DELETE", f"/api/templates/{doomed.id}", cast.x).status_code == 204
    assert services.template_names(session, [meeting]) == {doomed.id: doomed.name}
    shown = call(ada, "GET", f"/api/meetings/{meeting.id}", cast.x)
    assert shown.status_code == 200 and shown.json()["template_name"] == doomed.name


def test_a_workspace_with_templates_is_not_reseeded_by_listing(app, session, cast):
    ada = sign_in(app, ADA)
    before = [t.id for t in live(session, cast.x.id)]
    for _ in range(2):
        assert call(ada, "GET", "/api/templates", cast.x).status_code == 200
    assert [t.id for t in live(session, cast.x.id)] == before


def test_the_default_templates_match_migration_0068s_copy():
    import importlib.util
    from pathlib import Path

    path = (
        Path(__file__).parent.parent
        / "alembic"
        / "versions"
        / "0068_default_templates_in_every_workspace.py"
    )
    spec = importlib.util.spec_from_file_location("seed_defaults", path)
    migration = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(migration)
    assert migration.DEFAULTS == accounts.DEFAULT_TEMPLATES


# ---- review fixes: a lost seeding race, and a stale tab -------------------------------------


def test_a_lost_seeding_race_still_finds_the_template_the_winner_committed(
    session, cast, engine, monkeypatch
):
    """GET /templates commits the four while a placement seeds the same empty workspace: the loser's
    insert adds nothing (ON CONFLICT DO NOTHING), and it must use what is there, not answer none."""
    from sqlalchemy.orm import Session

    from app import workspace_prefs

    empty(session, cast.x.id)
    real = teams.ensure_default_templates

    def winner_first(sess, team_id, owner_user_id=None):
        with Session(engine) as other:  # the other request, committed before this one's insert
            assert real(other, team_id) == 4
            other.commit()
        return 0  # what the loser's own insert reports: every name conflicted

    monkeypatch.setattr(teams, "ensure_default_templates", winner_first)
    found = workspace_prefs.usable_template_id(session, cast.x.id, cast.ada.id)
    assert found is not None
    assert session.get(Template, found).name == "General"


def test_a_stale_template_of_the_same_workspace_does_not_block_a_bot(app, session, cast, fake_bot):
    """An old form in a stale tab names a template that was deleted since: the workspace's default
    is used instead of a 400."""
    ada = sign_in(app, ADA)
    doomed = live(session, cast.x.id)[1]
    assert call(ada, "DELETE", f"/api/templates/{doomed.id}", cast.x).status_code == 204
    made = call(ada, "POST", "/api/meetings", cast.x, {"url": URL, "template_id": doomed.id})
    assert made.status_code == 201, made.text
    chosen = session.get(Template, session.get(Meeting, made.json()["id"]).template_id)
    assert chosen.team_id == cast.x.id and chosen.deleted_at is None


def test_a_template_of_another_workspace_or_none_at_all_is_still_a_400(
    app, session, cast, fake_bot
):
    ada = sign_in(app, ADA)
    elsewhere = live(session, cast.personal[cast.ada.id].id)[0]
    for template_id in (elsewhere.id, 999_999, 0, 2**40):
        refused = call(
            ada, "POST", "/api/meetings", cast.x, {"url": URL, "template_id": template_id}
        )
        error_of(refused, 400, "template_required")
    assert fake_bot.sent == []
