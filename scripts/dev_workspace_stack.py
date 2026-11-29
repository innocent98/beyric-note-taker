"""A local copy of the app with three workspaces for ONE person, so the switcher, Documents
and Recipes can be driven in a browser or over HTTP (the owner's "it still shows the other
workspace's draft" report, 2026-11-29). For development only: no keys, no model, no mail, and it
refuses to start against anything but a local scratch database.

    docker run -d --name ws-leak-pg -e POSTGRES_PASSWORD=scratch -p 55433:5432 postgres:16-alpine
    python scripts/dev_workspace_stack.py postgresql+psycopg://postgres:scratch@localhost:55433/postgres
    # in web/:  FASTAPI_INTERNAL_URL=http://127.0.0.1:8765 npx next dev -p 3100   (open http://localhost:3100)
    docker rm -f ws-leak-pg      # when done

The database `beyric_ws_stack` on that server is dropped and rebuilt (real migrations) every run.
The app listens on 127.0.0.1:8765 (`DEV_API_PORT`). Everyone signs in with the password printed at
start (a placeholder that exists only in this scratch database).

The cast (all @example.test, placeholders): Una (`una@`) owns her personal workspace P, the team
"Alpha team" (A) and the team "Beta team" (B), and has a meeting in each of the three (titles
"Alpha kickoff", "Beta review", "Personal check-in"; A's and B's are shared with the team). Tess
(`tess@`) is a member of A and B. No draft worker runs: a draft Una asks for stays `writing`;
`scripts/dev_workspace_flow.py` finishes drafts by SQL where a flow needs a ready one."""

import os
import sys
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent.parent
DB_NAME = "beyric_ws_stack"
PORT = int(os.environ.get("DEV_API_PORT", "8765"))
UNA, TESS = "una@example.test", "tess@example.test"
PASSWORD = "-".join(["scratch", "password", "placeholder"])
NOTES = "## Summary\nWe talked about {w}.\n\n## Decisions\n- Ship {w}.\n"


def main() -> None:
    admin_url = sys.argv[1] if len(sys.argv) > 1 else ""
    host = urlparse(admin_url).hostname
    if host not in ("localhost", "127.0.0.1", "::1"):
        sys.exit("give the URL of a LOCAL scratch Postgres (see the top of this file)")
    scratch_url = urlparse(admin_url)._replace(path=f"/{DB_NAME}").geturl()
    os.environ["DATABASE_URL"] = scratch_url
    os.environ["OWNER_EMAIL"] = "root@example.test"
    os.environ["OWNER_PASSWORD"] = PASSWORD
    os.environ["COOKIE_SECURE"] = "false"
    os.environ["SKRIBBY_API_KEY"] = "scratch-placeholder-not-a-key"
    os.environ["APP_ENV"] = "development"
    os.environ["SESSION_SECRET"] = "scratch-session-secret-not-a-secret-0123456789"

    import uvicorn
    from alembic import command
    from alembic.config import Config
    from sqlalchemy import create_engine, select, text
    from sqlalchemy.orm import Session

    from app import teams
    from app.accounts import create_user_defaults
    from app.main import create_app
    from app.models import Meeting, Team, TeamMember, Template, User
    from app.passwords import hash_password

    admin = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin.connect() as connection:
        connection.execute(text(f"drop database if exists {DB_NAME} with (force)"))
        connection.execute(text(f"create database {DB_NAME}"))
    admin.dispose()
    command.upgrade(Config(str(ROOT / "alembic.ini")), "head")

    engine = create_engine(scratch_url)
    with Session(engine) as session:

        def person(email: str, name: str) -> User:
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

        una, tess = person(UNA, "Una Example"), person(TESS, "Tess Example")

        def team(name: str) -> Team:
            row = Team(owner_user_id=una.id, name=name, is_personal=False)
            session.add(row)
            session.flush()
            session.add(TeamMember(team_id=row.id, user_id=una.id, role="owner"))
            session.add(TeamMember(team_id=row.id, user_id=tess.id, role="member"))
            session.commit()
            return row

        alpha, beta = team("Alpha team"), team("Beta team")
        home = teams.personal_team(session, una.id)
        general = session.scalars(
            select(Template).where(Template.owner_user_id == una.id, Template.name == "General")
        ).one()
        for title, workspace, shared, word in (
            ("Alpha kickoff", alpha, True, "alpha pricing"),
            ("Beta review", beta, True, "beta roadmap"),
            ("Personal check-in", home, False, "personal goals"),
        ):
            session.add(
                Meeting(
                    owner_user_id=una.id,
                    url=f"https://meet.google.com/abc-defg-{title[:3].lower()}",
                    platform="google_meet",
                    native_id=f"abc-defg-{title[:3].lower()}",
                    template_id=general.id,
                    status="ready",
                    step="done",
                    title=title,
                    notes=NOTES.format(w=word),
                    transcript=f"Una: we spoke about {word}.",
                    speaker_transcript=f"Una: we spoke about {word}.",
                    recorded_seconds=1200,
                    workspace_team_id=workspace.id,
                    shared_team_id=workspace.id if shared else None,
                )
            )
        session.commit()
        print(f"personal={home.id} alpha={alpha.id} beta={beta.id}", flush=True)
    engine.dispose()

    server = uvicorn.Server(
        uvicorn.Config(create_app(), host="127.0.0.1", port=PORT, log_level="warning")
    )
    threading.Thread(target=server.run, daemon=True).start()
    while not server.started:
        time.sleep(0.05)
    print(f"READY http://127.0.0.1:{PORT}  password={PASSWORD}  (Ctrl-C to stop)", flush=True)
    while True:
        time.sleep(3600)


if __name__ == "__main__":
    main()
