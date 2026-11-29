# ruff: noqa: E501  (SQL strings)
"""The owner's flow against `scripts/dev_workspace_stack.py`, over real HTTP, then what every
workspace shows for Documents and Recipes. Prints a table; touches only the scratch database.

    PYTHONPATH=. python scripts/dev_workspace_flow.py postgresql+psycopg://postgres:scratch@localhost:55433/beyric_ws_stack

Una asks for drafts in her three workspaces (P personal, A Alpha, B Beta), including a cross-meeting
one, one made from B's meeting while A is the active workspace, and one she shares with team A;
Tess shares two drafts of her own (one to A, one to B). The model is not called: every draft is
finished by SQL with a label as its title, so each row says where it was made.
"""

import sys
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from sqlalchemy import create_engine, text

BASE = "http://127.0.0.1:8765"
PASSWORD = "-".join(["scratch", "password", "placeholder"])
db_url = sys.argv[1]
if urlparse(db_url).hostname not in ("localhost", "127.0.0.1"):
    sys.exit("local scratch database only")
engine = create_engine(db_url)

client = httpx.Client(base_url=BASE, timeout=60)
csrf = client.get("/api/session").json()["csrf_token"]
csrf = client.post(
    "/api/session",
    json={"email": "una@example.test", "password": PASSWORD},
    headers={"X-CSRF-Token": csrf},
).json()["csrf_token"]


def call(method, path, team=None, **kw):
    headers = {"X-CSRF-Token": csrf}
    if team is not None:
        headers["X-Team-Id"] = str(team)
    return client.request(method, path, headers=headers, **kw)


with engine.begin() as c:
    ids = {r[1]: r[0] for r in c.execute(text("select id, name from teams where not is_personal"))}
    P = c.execute(
        text(
            "select t.id from teams t join users u on u.id = t.owner_user_id "
            "where t.is_personal and u.email = 'una@example.test'"
        )
    ).scalar_one()
    meetings = {r[1]: r[0] for r in c.execute(text("select id, title from meetings"))}
    users = {r[1]: r[0] for r in c.execute(text("select id, email from users"))}
A, B = ids["Alpha team"], ids["Beta team"]
M_A, M_B, M_P = meetings["Alpha kickoff"], meetings["Beta review"], meetings["Personal check-in"]
print("workspaces", {"P": P, "A": A, "B": B}, "meetings", {"A": M_A, "B": M_B, "P": M_P})

made: dict[str, int] = {}


def make(label, team, meeting_ids, key="follow_up_email", recipe_id=None):
    body = {"meeting_ids": meeting_ids}
    body.update({"recipe_id": recipe_id} if recipe_id else {"recipe_key": key})
    r = call("POST", "/api/documents", team, json=body)
    assert r.status_code == 202, (label, r.status_code, r.text)
    made[label] = r.json()["id"]
    print(
        f"  made {label:34} doc {r.json()['id']} header={team} -> team_id", r.json().get("team_id")
    )


make("A: from A's meeting, in A", A, [M_A])
make("A: cross-meeting, in A", A, [M_A], key="status_report")
make("B: from B's meeting, in B", B, [M_B])
make("B: from B's meeting, while in A", A, [M_B], key="proposal")
make("P: from my meeting, in P", P, [M_P])
make("A: shared to A", A, [M_A], key="client_briefing")

with engine.begin() as c:
    for label, doc in made.items():
        c.execute(
            text("update documents set status='ready', title=:t, blocks='[]' where id=:i"),
            {"t": label, "i": doc},
        )
    # Tess's own drafts, shared to a team she is in
    for label, team in (("TESS shared to A", A), ("TESS shared to B", B)):
        doc = c.execute(
            text(
                "insert into documents (owner_user_id, team_id, title, output_type, status, blocks, "
                "options, use_brief, left_out_count, edited, created_at, updated_at) values "
                "(:o, :t, :title, 'document', 'ready', '[]', '{}', true, 0, false, :n, :n) returning id"
            ),
            {"o": users["tess@example.test"], "t": team, "title": label, "n": datetime.now(UTC)},
        ).scalar_one()
        c.execute(
            text(
                "insert into document_shares (document_id, team_id, shared_by_user_id, created_at) "
                "values (:d, :t, :u, :n)"
            ),
            {"d": doc, "t": team, "u": users["tess@example.test"], "n": datetime.now(UTC)},
        )
r = call("POST", f"/api/documents/{made['A: shared to A']}/share")
print("share A draft ->", r.status_code, r.text[:120])


def titles(path, team, **params):
    r = call("GET", path, team, params=params)
    body = r.json()
    rows = body.get("documents") or body.get("recipes") or body.get("custom") or []
    return r.status_code, [row.get("title") or row.get("name") for row in rows]


print()
for name, team in (("P", P), ("A", A), ("B", B)):
    print(f"=== active workspace {name} (X-Team-Id {team})")
    print("  Mine         ", titles("/api/documents", team)[1])
    print("  Shared w/ me ", titles("/api/documents", team, shared="true")[1])
    print("  meeting A    ", titles("/api/documents", team, meeting_id=M_A)[1])
    print("  meeting B    ", titles("/api/documents", team, meeting_id=M_B)[1])
    lib = call("GET", "/api/recipes", team).json()
    print(
        "  recipes keys ",
        list(lib),
        " non-starter:",
        [
            (x["name"], x["source"])
            for x in lib.get("recipes", lib.get("library", []))
            if x.get("source") != "starter"
        ],
    )
