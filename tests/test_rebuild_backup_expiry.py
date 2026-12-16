"""The old transcript and notes a rebuild saves do not outlive their meeting, or 7 days.

`scripts/rebuild_meeting_from_evidence.py` writes them to `AUDIO_DIR/rebuild-backups/`. Deleting
the meeting (by hand, with a team, or with an account) removes them, and the worker's hourly jobs
remove the old ones. About half of these tests are about what must NOT be deleted.
"""

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from app import deletion, pipeline, services, team_delete, worker
from scripts import rebuild_meeting_from_evidence as rebuild
from tests.test_audio_orphans import (  # noqa: F401  (fixtures used by name)
    DownProvider,
    audio_dir,
    make_meeting,
    owner,
    template,
)
from tests.test_multi_team_leaks import new_team
from tests.test_web import make_user

NOW = datetime(2026, 3, 10, 12, 0, tzinfo=UTC)
NEVER_ISSUED = 987654


@pytest.fixture
def folder(audio_dir):
    return audio_dir / "rebuild-backups"


def backup(folder: Path, meeting_id: int, saved: datetime) -> Path:
    folder.mkdir(exist_ok=True)
    path = folder / f"meeting-{meeting_id}-{saved:%Y%m%dT%H%M%S%fZ}.json"
    path.write_text('{"transcript": "made up words"}')
    return path


def finished(session, owner, template, **fields):
    # `audio_deleted_at` set: deleting it asks no bot provider anything.
    return make_meeting(session, owner, template, status="ready", audio_deleted_at=NOW, **fields)


# ---- deleting the meeting ----


def test_deleting_a_meeting_removes_its_backups_and_nobody_elses(session, owner, template, folder):
    gone, kept = finished(session, owner, template), finished(session, owner, template)
    first = backup(folder, gone.id, NOW)
    second = backup(folder, gone.id, NOW - timedelta(days=1))
    other = backup(folder, kept.id, NOW)

    services.delete_meeting(session, None, gone)

    assert not first.exists() and not second.exists()
    assert other.is_file()


def test_closing_an_account_removes_its_meetings_backups(session, owner, template, folder):
    stranger = make_user(session, "other@example.test")
    mine = finished(session, owner, template)
    theirs = finished(session, stranger, template)
    gone, kept = backup(folder, mine.id, NOW), backup(folder, theirs.id, NOW)

    deletion.purge_user(session, owner, DownProvider(), force=True)

    assert not gone.exists()
    assert kept.is_file()


def test_deleting_a_team_removes_the_backups_of_the_meetings_it_deletes(
    session, owner, template, folder
):
    team = new_team(session, owner, "Made-up team")
    former = make_user(session, "former@example.test")
    former.status = "deleted"
    session.commit()
    meeting = finished(session, former, template, owner_team_id=team.id, workspace_team_id=team.id)
    path = backup(folder, meeting.id, NOW)

    team_delete.delete_team(session, None, team.id, owner)

    assert not path.exists()


def test_a_backup_that_cannot_be_removed_does_not_stop_the_delete(
    session, owner, template, folder, monkeypatch, caplog
):
    meeting = finished(session, owner, template)
    meeting_id = meeting.id
    path = backup(folder, meeting_id, NOW)

    def unlink(self, *args, **kwargs):
        raise PermissionError("no")

    monkeypatch.setattr(Path, "unlink", unlink)
    services.delete_meeting(session, None, meeting)

    assert path.is_file()
    assert f"meeting {meeting_id}: could not remove a rebuild backup" in caplog.text


# ---- the worker's sweep ----


def test_a_backup_is_kept_for_seven_days_then_removed(session, owner, template, folder):
    meeting = finished(session, owner, template)
    old = backup(folder, meeting.id, NOW - timedelta(days=7, seconds=1))
    young = backup(folder, meeting.id, NOW - timedelta(days=6, hours=23))

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1

    assert not old.exists() and young.is_file()


def test_the_file_the_script_writes_is_one_the_sweep_knows(session, owner, template, folder):
    meeting = finished(session, owner, template)
    path = rebuild.save_backup(meeting, folder, NOW - timedelta(days=8))
    assert path.parent == pipeline.rebuild_backup_dir()

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1

    assert not path.exists()


def test_a_backup_left_behind_by_a_deleted_meeting_goes_at_once(session, owner, template, folder):
    meeting = finished(session, owner, template)
    meeting_id = meeting.id
    session.delete(meeting)
    session.commit()
    path = backup(folder, meeting_id, NOW)

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1
    assert not path.exists()


def test_a_young_backup_of_a_number_never_issued_is_kept_until_it_is_old(session, folder):
    """A wrong or restored database must not make a fresh backup look left behind. Age does not
    depend on the database, so an old one still goes."""
    young = backup(folder, NEVER_ISSUED, NOW)
    old = backup(folder, NEVER_ISSUED, NOW - timedelta(days=8))

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1

    assert young.is_file() and not old.exists()


def test_nothing_else_under_the_audio_folder_is_touched(audio_dir, session, folder, tmp_path):
    long_ago = NOW - timedelta(days=30)
    expired = backup(folder, NEVER_ISSUED, long_ago)
    name = expired.name
    elsewhere = tmp_path / "elsewhere.json"
    elsewhere.write_text("{}")
    (audio_dir / "1").mkdir()
    (folder / "sub").mkdir()
    kept = [
        audio_dir / name,  # the right name in the wrong place
        audio_dir / "1" / name,
        folder / "sub" / name,
        folder / "notes.txt",
        folder / "meeting-1.json",
        folder / f"{name}.bak",
        folder / f"copy-of-{name}",
        folder / "meeting-0-20260101T000000000000Z.json",
        folder / "meeting-1-20261399T000000000000Z.json",  # not a date
    ]
    for path in kept:
        path.write_text("{}")
    link = folder / "meeting-5-20260101T000000000000Z.json"
    link.symlink_to(elsewhere)

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1

    assert not expired.exists()
    assert all(path.is_file() for path in kept)
    assert link.is_symlink() and elsewhere.is_file()


def test_a_backup_folder_that_is_a_link_is_not_followed(session, folder, tmp_path):
    target = tmp_path / "somewhere"
    path = backup(target, NEVER_ISSUED, NOW - timedelta(days=30))
    folder.symlink_to(target)

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 0
    assert path.is_file()


def test_no_backup_folder_is_nothing_to_do(session, audio_dir):
    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 0


def test_one_backup_that_cannot_be_removed_does_not_stop_the_others(
    session, folder, monkeypatch, caplog
):
    stuck = backup(folder, NEVER_ISSUED, NOW - timedelta(days=9))
    other = backup(folder, NEVER_ISSUED, NOW - timedelta(days=8))
    real = Path.unlink

    def unlink(self, *args, **kwargs):
        if self == stuck:
            raise PermissionError("no")
        real(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", unlink)

    assert pipeline.delete_expired_rebuild_backups(session, NOW) == 1
    assert stuck.is_file() and not other.exists()
    assert f"meeting {NEVER_ISSUED}: could not remove a rebuild backup" in caplog.text


def test_the_workers_hourly_jobs_remove_old_backups(session, folder, caplog):
    path = backup(folder, NEVER_ISSUED, NOW - timedelta(days=8))
    with caplog.at_level(logging.INFO):
        worker.hourly_jobs(session, NOW, provider=DownProvider())
    assert not path.exists()
    assert "deleted 1 rebuild backups" in caplog.text
