"""Drive "a meeting recorded in a team workspace is shared with that team by default" over real
HTTP and save every exchange for the frontend guide (`docs/fe-integration-guide-workspaces.md`).

    PYTHONPATH=. python scripts/capture_team_meetings_shared.py postgresql+psycopg://USER:PASS@HOST:PORT/postgres

Same method as `capture_auto_share_label.py`: a scratch database with the real migrations (the
whole chain, so migration 0068 runs against rows that look like the ones production holds), the
real app under uvicorn on a free local port, httpx for every call, every exchange saved to
`docs/fe-captures/team-meetings-shared/NN-name.json` (set `CAPTURE_OUT` to write somewhere else).

What is NOT real: the bot provider (a stand-in that takes the link and sends nothing), the notes,
and the calendar scheduler: the calendar path is `placement.place_bot` called with the very request
`app/join_runner.py` builds (source `calendar`, the connection's workspace). No model is called and
no mail leaves this machine. Every person and address is a placeholder.

The cast: Ada owns "Luran Team" (made before the Workspaces release: `share_new_meetings` false,
the stale value) and "Class Team" (made after: true). Pat is an admin and Quinn a plain member of
both. Outsider Olu belongs to neither and owns "Other Team".
"""

import json
import os
import socket
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
OUT = Path(os.environ.get("CAPTURE_OUT") or ROOT / "docs" / "fe-captures" / "team-meetings-shared")
DB_NAME = "notetaker_capture_team_shared"
ADA = "owner@example.test"  # the account migration 0006 creates (a placeholder)
PAT, QUINN, OLU = "pat@example.test", "quinn@example.test", "olu@example.test"
PASSWORD = "-".join(["capture", "password", "placeholder"])
MEET = "https://meet.google.com/abc-defg-hij"


def database_urls(admin_url: str) -> tuple[str, str]:
    parsed = urlparse(admin_url)
    return admin_url, parsed._replace(path=f"/{DB_NAME}").geturl()


admin_url, scratch_url = database_urls(sys.argv[1] if len(sys.argv) > 1 else "")
os.environ["DATABASE_URL"] = scratch_url
os.environ["OWNER_EMAIL"] = ADA
os.environ["OWNER_PASSWORD"] = PASSWORD
os.environ["SKRIBBY_API_KEY"] = "capture-placeholder-key"  # the stand-in provider replaces it

import httpx  # noqa: E402
import uvicorn  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import create_engine, select, text  # noqa: E402
from sqlalchemy.orm import Session  # noqa: E402

from app import services, teams  # noqa: E402
from app.accounts import create_user_defaults  # noqa: E402
from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models import Meeting, TeamMember, User  # noqa: E402
from app.passwords import hash_password  # noqa: E402


class Recorder:
    count = 0

    def __init__(self, base_url: str, who: str) -> None:
        self.http = httpx.Client(base_url=base_url, follow_redirects=False, timeout=120)
        self.csrf: str | None = None
        self.who = who
        self.masks: dict[str, str] = {}

    def mask(self, token: str) -> str:
        return self.masks.setdefault(token, f"<csrf-{chr(ord('A') + len(self.masks))}>")

    def call(self, name, method, path, *, body=None, note="", team=None):
        headers = {"X-CSRF-Token": self.csrf} if self.csrf and method != "GET" else {}
        if team is not None:
            headers["X-Team-Id"] = str(team)
        had_cookie = "session" in self.http.cookies
        response = self.http.request(method, path, json=body, headers=headers)
        data = response.json() if "json" in response.headers.get("content-type", "") else None
        if isinstance(data, dict) and "csrf_token" in data:
            self.csrf = data["csrf_token"]
        Recorder.count += 1
        sent = {k: self.mask(v) if k == "X-CSRF-Token" else v for k, v in headers.items()}
        if had_cookie:
            sent["Cookie"] = "session=<cookie>"
        shown = json.loads(json.dumps(data))
        if isinstance(shown, dict) and "csrf_token" in shown:
            shown["csrf_token"] = self.mask(shown["csrf_token"])
        record = {
            "note": note,
            "as": self.who,
            "request": {"method": method, "path": path, "headers": sent, "body": body},
            "response": {"status": response.status_code, "body": shown},
        }
        file = OUT / f"{Recorder.count:02d}-{name}.json"
        file.write_text(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
        print(f"{file.name:58} {self.who:6} {method:6} {path:44} -> {response.status_code}")
        return response


def start_server(app) -> tuple[uvicorn.Server, str]:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning"))
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    return server, f"http://127.0.0.1:{port}"


def prepare_database() -> None:
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"drop database if exists {DB_NAME} with (force)"))
        connection.execute(text(f"create database {DB_NAME}"))
    admin.dispose()
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")


def make_person(session, email: str, name: str) -> User:
    user = User(
        email=email,
        name=name,
        password_hash=hash_password(PASSWORD),
        email_verified_at=datetime.now(UTC),
    )
    session.add(user)
    session.commit()
    create_user_defaults(session, user)
    teams.ensure_personal_team(session, user)
    session.commit()
    return user


class StandInProvider:
    """Takes a link and sends nothing: no bot joins anything."""

    def send_bot(self, url, **options):
        return 4242

    def stop_bot(self, platform, native_id):
        return None


def seed(engine) -> dict:
    """Two teams of Ada's as production holds them. The old one is "Luran Team": made before the
    Workspaces release, so `share_new_meetings` is the false it was stored with (the column default
    until then). "Class Team" is made now: true."""
    from app import entitlements

    entitlements.max_owned_teams = lambda *a, **k: None  # the capture needs two teams on one plan
    with Session(engine) as session:
        ada = session.scalars(select(User).where(User.email == ADA)).one()
        ada.name = "Ada Example"
        session.commit()
        teams.ensure_personal_team(session, ada)
        pat = make_person(session, PAT, "Pat Example")
        quinn = make_person(session, QUINN, "Quinn Example")
        olu = make_person(session, OLU, "Olu Outsider")
        luran = teams.create_owned_team(session, ada, "Luran Team")
        luran.share_new_meetings = False  # what the stored row says for a team made before
        cls = teams.create_owned_team(session, ada, "Class Team", kind="class")
        other = teams.create_owned_team(session, olu, "Other Team")
        for team in (luran, cls):
            session.add_all(
                [
                    TeamMember(team_id=team.id, user_id=pat.id, role="admin"),
                    TeamMember(team_id=team.id, user_id=quinn.id, role="member"),
                ]
            )
        session.commit()
        return {
            "luran": luran.id,
            "class": cls.id,
            "other": other.id,
            "ada_home": teams.personal_team(session, ada.id).id,
            "uids": {"ada": ada.id, "pat": pat.id, "quinn": quinn.id, "olu": olu.id},
        }


def login(base: str, who: str, email: str) -> Recorder:
    handle = Recorder(base, who)
    handle.call(f"session-{who.lower()}", "GET", "/api/session")
    handle.call(
        f"login-{who.lower()}", "POST", "/api/session", body={"email": email, "password": PASSWORD}
    )
    return handle


def finish_notes(engine, meeting_id: int) -> None:
    """What the pipeline does when notes are first written, minus the model: the meeting becomes
    ready with notes, then the one call it makes for the share default."""
    with Session(engine) as session:
        meeting = session.get(Meeting, meeting_id)
        meeting.notes = "## Summary\nA short planning call.\n"
        meeting.status, meeting.step = "ready", "done"
        teams.apply_share_default(session, meeting)
        session.commit()


def row(engine, meeting_id: int) -> dict:
    """What the database holds for the meeting: the evidence behind what the page says."""
    with Session(engine) as session:
        m = session.get(Meeting, meeting_id)
        return {
            "id": m.id,
            "source": m.source,
            "workspace_team_id": m.workspace_team_id,
            "shared_team_id": m.shared_team_id,
            "kept_private": m.kept_private,
        }


def calendar_meeting(engine, user_id: int, workspace: int, code: str) -> int:
    """The calendar auto-join path: `placement.place_bot` with the request `join_runner._place`
    builds (source `calendar`, born in the connection's workspace)."""
    from app.placement import PlacementRequest, place_bot

    with Session(engine) as session:
        meeting = place_bot(
            session,
            StandInProvider(),
            PlacementRequest(
                user_id=user_id,
                platform="google_meet",
                native_id=code,
                meeting_url=f"https://meet.google.com/{code}",
                template_id=None,
                source="calendar",
                title="Planning (calendar)",
                adopt_orphan=True,
                expected_seconds=1800,
                workspace_team_id=workspace,
            ),
            now=datetime.now(UTC),
            wait_seconds=0,
        )
        session.commit()
        return meeting.id


def run(base: str, seeded: dict, engine) -> None:
    table: list[dict] = []
    people = {
        "Ada": (ADA, "owner"),
        "Pat": (PAT, "admin"),
        "Quinn": (QUINN, "member"),
    }
    handles = {who: login(base, who, email) for who, (email, _) in people.items()}
    olu = login(base, "Olu", OLU)
    for tname in ("luran", "class"):
        tid = seeded[tname]
        for who, (_, role) in people.items():
            h = handles[who]
            template = h.call(
                f"{tname}-{who.lower()}-templates", "GET", "/api/templates", team=tid
            ).json()["templates"][0]["id"]
            code = f"{'abc' if tname == 'luran' else 'xyz'}-{who[:3].lower()}x-web"
            created = h.call(
                f"{tname}-{who.lower()}-web-created",
                "POST",
                "/api/meetings",
                team=tid,
                body={"url": f"https://meet.google.com/{code}", "template_id": template},
                note=f"{who} ({role}) sends the bot from the web into the {tname} workspace.",
            ).json()
            finish_notes(engine, created["id"])
            detail = h.call(
                f"{tname}-{who.lower()}-web-detail",
                "GET",
                f"/api/meetings/{created['id']}",
                note="The meeting page's data: the sharing card reads shared_with_team, team, "
                "can_share, can_move.",
            ).json()
            table.append(
                {
                    "workspace": tname,
                    "role": role,
                    "path": "web send bot",
                    **row(engine, created["id"]),
                    "shared_with_team": detail["shared_with_team"],
                    "team": detail["team"],
                }
            )
            cal_id = calendar_meeting(engine, seeded["uids"][who.lower()], tid, f"{code[:-3]}cal")
            finish_notes(engine, cal_id)
            cdetail = h.call(
                f"{tname}-{who.lower()}-calendar-detail",
                "GET",
                f"/api/meetings/{cal_id}",
                note="Born through the calendar auto-join path.",
            ).json()
            table.append(
                {
                    "workspace": tname,
                    "role": role,
                    "path": "calendar auto-join",
                    **row(engine, cal_id),
                    "shared_with_team": cdetail["shared_with_team"],
                    "team": cdetail["team"],
                }
            )
    # Personal workspace stays private.
    ada = handles["Ada"]
    t = ada.call("personal-templates", "GET", "/api/templates", team=seeded["ada_home"]).json()[
        "templates"
    ][0]["id"]
    p = ada.call(
        "personal-web-created",
        "POST",
        "/api/meetings",
        team=seeded["ada_home"],
        body={"url": "https://meet.google.com/per-sona-lxx", "template_id": t},
        note="Ada records into her Personal workspace.",
    ).json()
    finish_notes(engine, p["id"])
    table.append(
        {"workspace": "personal", "role": "owner", "path": "web send bot", **row(engine, p["id"])}
    )
    # Keep private (the existing unshare) and share again, on a meeting born shared in Luran Team.
    first = next(r for r in table if r["workspace"] == "luran" and r["path"] == "web send bot")
    ada.call(
        "luran-keep-private",
        "DELETE",
        f"/api/meetings/{first['id']}/share",
        team=seeded["luran"],
        note="Ada presses Keep private: shared_with_team false, team null, kept_private true.",
    )
    ada.call(
        "luran-kept-private-detail",
        "GET",
        f"/api/meetings/{first['id']}",
        note="The card now says Private to you / You kept this meeting private.",
    )
    handles["Pat"].call(
        "luran-kept-private-as-admin",
        "GET",
        f"/api/meetings/{first['id']}",
        note="Pat (an admin) cannot read it: a private meeting is the recorder's alone.",
    )
    ada.call(
        "luran-share-again",
        "POST",
        f"/api/meetings/{first['id']}/share",
        team=seeded["luran"],
        body={"team_id": seeded["luran"]},
        note="Ada presses Share with Luran Team: shared again, kept_private false.",
    )
    handles["Pat"].call(
        "luran-teammate-detail",
        "GET",
        f"/api/meetings/{first['id']}",
        note="A teammate reads it: can_share false, kept_private false, shared_by names Ada.",
    )
    handles["Quinn"].call(
        "members-luran-as-member",
        "GET",
        "/api/team/members",
        team=seeded["luran"],
        note="A plain member also gets the team's names and emails (the Share notes dialog list).",
    )
    # What the Share notes dialog is given: the team members list, by workspace.
    ada.call(
        "members-luran-as-ada",
        "GET",
        "/api/team/members",
        team=seeded["luran"],
        note="The people the Share notes dialog can list for Luran Team.",
    )
    olu.call(
        "members-luran-as-outsider",
        "GET",
        "/api/team/members",
        team=seeded["luran"],
        note="Olu is not in Luran Team: refused.",
    )
    print(json.dumps(table, indent=1))
    (OUT / "table.json").write_text(json.dumps(table, indent=2) + "\n")


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.json"):
        old.unlink()
    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"drop database if exists {DB_NAME} with (force)"))
        connection.execute(text(f"create database {DB_NAME}"))
    admin.dispose()
    cfg = Config(str(ROOT / "alembic.ini"))
    engine = create_engine(scratch_url)
    # Production's shape: the chain up to the last migration that shipped, then the teams as they
    # were stored, then whatever migrations the branch adds (0068 flips the stale default).
    command.upgrade(cfg, os.environ.get("BEFORE_REVISION", "0066"))
    seeded = seed(engine)
    with engine.connect() as conn:
        stale = conn.execute(
            text("select count(*) from teams where not is_personal and not share_new_meetings")
        ).scalar()
    command.upgrade(cfg, "head")
    print(f"team workspaces stored with sharing off before the migration (changed by it): {stale}")
    settings = Settings(
        _env_file=None,
        app_env="test",
        session_secret="capture-secret-" + "x" * 30,
        cookie_secure=False,
        database_url=scratch_url,
        public_base_url="https://notes.example.test",
        skribby_api_key="capture-placeholder-key",
    )
    app = create_app(settings)
    app.dependency_overrides[services.get_bot_provider] = lambda: StandInProvider()
    server, base = start_server(app)
    try:
        run(base, seeded, engine)
    finally:
        server.should_exit = True
        engine.dispose()


if __name__ == "__main__":
    main()
