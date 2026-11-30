"""Drive "every workspace has the four default templates" over real HTTP and save every exchange
for the frontend guide (docs/fe-integration-guide-workspaces.md, section "Default templates").

    python scripts/capture_workspace_default_templates.py postgresql+psycopg://USER:PASS@HOST:PORT/postgres

Same method as `capture_workspaces.py`: a scratch database with the real migrations, the real app
under uvicorn on a free local port, httpx for every call, every exchange saved to
`docs/fe-captures/workspaces/default-templates-NN-name.json`. The one stand-in is the bot host
(`FakeBotHost`, no bot is really sent) so a meeting can be started; the routes, the checks and
the rows are real.

The cast (placeholders): Ada owns "Luran Team" and "Second team", made the way the cutover left
production's teams (a row in `teams`, NO templates); Pat is a member of Luran Team.
"""

import sys

import capture_workspaces as base

OUT = base.ROOT / "docs" / "fe-captures" / "workspaces"
PREFIX = "default-templates-"
sys.path.insert(0, str(base.ROOT))

from sqlalchemy import create_engine, select  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import services  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Template, User  # noqa: E402
from tests.fakes.bot_host import FakeBotHost  # noqa: E402


def main() -> None:
    if not sys.argv[1:]:
        sys.exit(__doc__)
    base.prepare_database()
    for old in [*OUT.glob(f"{PREFIX}*.json"), *OUT.glob(f"[0-9][0-9]-{PREFIX}*.json")]:
        old.unlink()
    OUT.mkdir(parents=True, exist_ok=True)
    base.Recorder.count = 0
    settings = Settings(
        _env_file=None,
        app_env="test",
        session_secret="capture-secret-" + "x" * 30,
        cookie_secure=False,
        database_url=base.scratch_url,
        public_base_url="https://notes.example.test",
        bot_max_local=5,
        user_bot_limit=5,
    )
    app = create_app(settings)
    app.dependency_overrides[services.get_bot_provider] = lambda: FakeBotHost()
    server, url = base.start_server(app)
    engine = create_engine(base.scratch_url)
    try:
        with Session(engine) as session:
            ada = session.scalars(select(User).where(User.email == base.ADA)).one()  # made by 0006
            pat = base.make_person(session, base.PAT, "Pat Example")
            luran = base.make_team(session, ada, "Luran Team", pat)
            second = base.make_team(session, ada, "Second team")
            ids = {"luran": luran.id, "second": second.id}
            assert (
                session.scalars(select(Template.id).where(Template.team_id.in_(ids.values()))).all()
                == []
            )
        run(url, ids, engine)
    finally:
        server.should_exit = True
        engine.dispose()


class Recorder(base.Recorder):
    def call(self, name, method, path, **kw):
        return super().call(PREFIX + name, method, path, **kw)


def run(url, ids, engine) -> None:
    ada, pat = Recorder(url, "Ada"), Recorder(url, "Pat")
    for who in (ada, pat):
        who.call("session", "GET", "/api/session", note="the CSRF token for this session")
    ada.call(
        "login",
        "POST",
        "/api/session",
        body={"email": base.ADA, "password": base.PASSWORD},
        note="Ada signs in",
    )
    pat.call(
        "login",
        "POST",
        "/api/session",
        body={"email": base.PAT, "password": base.PASSWORD},
        note="Pat signs in",
    )
    luran, second = ids["luran"], ids["second"]
    meet = "https://meet.google.com/{}"

    ada.call(
        "list-empty-workspace",
        "GET",
        "/api/templates",
        team=luran,
        note="Luran Team has NO template rows (as production's was after the cutover). Listing "
        "gives it the four defaults and returns them: never an empty list.",
    )
    ada.call(
        "list-again",
        "GET",
        "/api/templates",
        team=luran,
        note="Listed again: the same four, nothing added twice.",
    )
    pat.call(
        "list-member",
        "GET",
        "/api/templates",
        team=luran,
        note="A plain member sees the same four.",
    )

    # Second team: empty again, then start a meeting with no template chosen at all.
    sent = ada.call(
        "send-bot-no-template",
        "POST",
        "/api/meetings",
        team=second,
        body={"url": meet.format("aaa-bbbb-ccc")},
        note="Second team has no template rows and `template_id` is left out: the meeting "
        "is created with the workspace's default (General) and its four are added.",
    )
    meeting_id = sent.json()["id"]
    ada.call(
        "meeting-detail",
        "GET",
        f"/api/meetings/{meeting_id}",
        team=second,
        note="The meeting names the template it was written with.",
    )
    ada.call(
        "templates-after-send",
        "GET",
        "/api/templates",
        team=second,
        note="Second team now lists the four as real rows.",
    )
    with Session(engine) as session:
        other = session.scalars(select(Template).where(Template.team_id == luran)).first()
    ada.call(
        "send-bot-foreign-template",
        "POST",
        "/api/meetings",
        team=second,
        body={"url": meet.format("ddd-eeee-fff"), "template_id": other.id},
        note="A template of ANOTHER workspace is still refused (400 `template_required`).",
    )
    ada.call(
        "send-bot-null-template",
        "POST",
        "/api/meetings",
        team=second,
        body={"url": meet.format("ggg-hhhh-iii"), "template_id": None},
        note="`template_id: null` is the same as leaving it out.",
    )

    # The last template cannot be deleted.
    rows = ada.call(
        "list-for-delete",
        "GET",
        "/api/templates",
        team=second,
        note="The four, to delete one by one.",
    ).json()["templates"]
    for row in rows[:-1]:
        ada.call(
            "delete-one",
            "DELETE",
            f"/api/templates/{row['id']}",
            team=second,
            note="Deleting one of several is fine.",
        )
    ada.call(
        "delete-last",
        "DELETE",
        f"/api/templates/{rows[-1]['id']}",
        team=second,
        note="The last template of a workspace cannot be deleted.",
    )

    for file in sorted(
        OUT.glob(f"[0-9][0-9]-{PREFIX}*.json")
    ):  # `NN-default-templates-x` -> `default-templates-NN-x`
        number, rest = file.name.split("-", 1)
        file.rename(OUT / f"{PREFIX}{number}-{rest[len(PREFIX) :]}")
    print(f"\n{base.Recorder.count} exchanges saved to {OUT} ({PREFIX}*)")


if __name__ == "__main__":
    main()
