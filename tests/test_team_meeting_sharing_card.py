"""What the meeting page's sharing card and the Share notes dialog are given for a meeting recorded
in a team workspace: whether it is shared, whether the recorder kept it private, and who the dialog
may list. Cast and helpers are those of `test_workspace_birth_share`.
"""

# ruff: noqa: F811  (fixtures are imported by name and used as arguments)
from app import accounts
from tests.test_api import (  # noqa: F401  (fixtures used by name)
    anon,
    anon_client,
    api,
    app,
    client,
    fake_bot,
    fake_openai,
    owner,
    template,
)
from tests.test_team_visibility import sign_in
from tests.test_web import make_user
from tests.test_workspace_birth_share import (  # noqa: F401
    ADA,
    PAT,
    cast,
    record,
    template_in,
)


def detail(handle, meeting_id):
    response = handle.get(f"/api/meetings/{meeting_id}")
    assert response.status_code == 200, response.text
    return response.json()


def test_a_meeting_born_in_a_team_says_shared_and_not_kept_private(app, session, cast, fake_bot):
    ada = sign_in(app, ADA)
    body = detail(ada, record(ada, cast.x, template_in(session, cast.x).id))
    assert body["shared_with_team"] is True
    assert body["team"]["id"] == cast.x.id and body["team"]["name"] == "X"
    assert body["kept_private"] is False
    assert body["workspace"]["is_personal"] is False and body["can_share"] is True


def test_keep_private_is_told_to_the_recorder_and_sharing_again_clears_it(
    app, session, cast, fake_bot
):
    ada = sign_in(app, ADA)
    meeting_id = record(ada, cast.x, template_in(session, cast.x).id)
    assert ada.delete(f"/api/meetings/{meeting_id}/share").status_code == 200
    kept = detail(ada, meeting_id)
    assert (kept["shared_with_team"], kept["team"], kept["kept_private"]) == (False, None, True)
    assert kept["workspace"]["name"] == "X"  # the card can name the workspace it was held in
    again = ada.post(f"/api/meetings/{meeting_id}/share", {"team_id": cast.x.id})
    assert again.status_code == 200
    assert detail(ada, meeting_id)["kept_private"] is False


def test_a_teammate_is_never_told_whether_the_recorder_kept_it_private(
    app, session, cast, fake_bot
):
    ada = sign_in(app, ADA)
    meeting_id = record(ada, cast.x, template_in(session, cast.x).id)
    body = detail(sign_in(app, PAT), meeting_id)
    assert body["kept_private"] is False and body["can_share"] is False


def test_the_share_dialog_lists_only_the_members_of_the_meetings_own_workspace(
    app, session, cast, fake_bot
):
    """The dialog's list is `GET /api/team/members` for the meeting's workspace: Pat sees X's
    people when she asks for X, and 404 for a team she is not in (W has Pat; stranger has none)."""
    pat = sign_in(app, PAT)
    rows = pat.client.get("/api/team/members", headers={"X-Team-Id": str(cast.x.id)})
    assert rows.status_code == 200
    emails = {m["email"] for m in rows.json()["members"]}
    assert emails == {ADA, PAT, "quinn@example.test"}
    assert all(m["name"] for m in rows.json()["members"])
    stranger = make_user(session, "zed@example.test")
    accounts.create_user_defaults(session, stranger)
    zed = sign_in(app, "zed@example.test")
    refused = zed.client.get("/api/team/members", headers={"X-Team-Id": str(cast.x.id)})
    assert refused.status_code == 404
    assert refused.json()["error"]["code"] == "not_found"
