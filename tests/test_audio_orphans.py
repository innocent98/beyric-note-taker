"""A deleted meeting takes its audio with it, and folders already left behind are swept.

Two halves: `web` (which deletes a meeting) must see the audio volume at all
(`test_every_service_that_deletes_audio_mounts_it`), and the worker's hourly sweep
(`pipeline.delete_orphan_audio`) removes folders whose meeting row is gone. Most of the sweep's
tests are about what it must NOT delete.
"""

from datetime import UTC, datetime
from pathlib import Path

import pytest

from app import pipeline, worker
from app.config import Settings
from app.models import Meeting, Template
from tests.test_compose_services import _services
from tests.test_web import make_user

AUDIO_VOLUME = "- audiodata:/srv/data/audio"


# `web`: meeting and team delete, and `scripts/delete_user.py`. `worker`: the pipeline, the
# retention sweep and account purge.
@pytest.mark.parametrize("name", ["web", "worker"])
def test_every_service_that_deletes_audio_mounts_it(name):
    assert AUDIO_VOLUME in _services()[name]


@pytest.fixture
def audio_dir(tmp_path, monkeypatch):
    root = tmp_path / "audio"
    root.mkdir()
    monkeypatch.setattr(pipeline, "get_settings", lambda: Settings(audio_dir=str(root)))
    return root


@pytest.fixture
def owner(session):
    return make_user(session)


@pytest.fixture
def template(session, owner):
    row = Template(owner_user_id=owner.id, name="General", instructions="Be brief.")
    session.add(row)
    session.commit()
    return row


def make_meeting(session, owner, template, **fields) -> Meeting:
    meeting = Meeting(
        owner_user_id=owner.id,
        url="u",
        platform="zoom",
        native_id="1",
        template_id=template.id,
        **fields,
    )
    session.add(meeting)
    session.commit()
    return meeting


def recording(root: Path, name: object) -> Path:
    folder = root / str(name)
    (folder / "chunks").mkdir(parents=True)
    (folder / "source.webm").write_bytes(b"a")
    (folder / "chunks" / "chunk_000.webm").write_bytes(b"a")
    return folder


def deleted_meeting_folder(session, root, owner, template) -> Path:
    """What the bug left: a folder whose meeting row is gone."""
    meeting = make_meeting(session, owner, template, status="ready")
    folder = recording(root, meeting.id)
    session.delete(meeting)
    session.commit()
    return folder


def test_a_folder_with_no_meeting_is_removed(session, owner, template, audio_dir):
    folder = deleted_meeting_folder(session, audio_dir, owner, template)
    assert pipeline.delete_orphan_audio(session) == 1
    assert not folder.exists()
    assert pipeline.delete_orphan_audio(session) == 0


@pytest.mark.parametrize("status", ["bot_sent", "processing", "ready", "failed"])
def test_the_folder_of_an_existing_meeting_is_kept(session, owner, template, audio_dir, status):
    meeting = make_meeting(session, owner, template, status=status)
    folder = recording(audio_dir, meeting.id)
    assert pipeline.delete_orphan_audio(session) == 0
    assert (folder / "source.webm").is_file()


def test_only_numbered_meeting_folders_are_ever_removed(session, owner, template, audio_dir):
    orphan = deleted_meeting_folder(session, audio_dir, owner, template)
    backups = audio_dir / "rebuild-backups"
    backups.mkdir()
    (backups / "meeting-1-20261117T000000Z.json").write_text("{}")
    others = [recording(audio_dir, name) for name in ("lost+found", "0001", "1a", "-1", "0", "١")]
    plain_file = audio_dir / "999"  # a file, not a folder
    plain_file.write_bytes(b"a")
    make_meeting(session, owner, template)  # so that the ids above are not merely "never issued"

    assert pipeline.delete_orphan_audio(session) == 1

    assert not orphan.exists()
    assert (backups / "meeting-1-20261117T000000Z.json").is_file()
    assert all((folder / "source.webm").is_file() for folder in others)
    assert plain_file.is_file()


def test_a_link_is_neither_removed_nor_followed(session, owner, template, audio_dir, tmp_path):
    meeting = make_meeting(session, owner, template)
    target = recording(tmp_path, "elsewhere")
    link = audio_dir / str(meeting.id)
    link.symlink_to(target)
    session.delete(meeting)
    session.commit()
    assert pipeline.delete_orphan_audio(session) == 0
    assert link.is_symlink() and (target / "source.webm").is_file()


def test_a_number_this_database_never_issued_is_kept(session, owner, template, audio_dir):
    """A wrong, empty or restored database must not make every recording look left behind."""
    never_issued = [recording(audio_dir, name) for name in (7, 99999999999999999999)]
    assert pipeline.delete_orphan_audio(session) == 0  # no meeting was ever made here
    make_meeting(session, owner, template)
    assert pipeline.delete_orphan_audio(session) == 0
    assert all(folder.is_dir() for folder in never_issued)


def test_no_audio_folder_at_all_is_nothing_to_do(session, audio_dir):
    audio_dir.rmdir()
    assert pipeline.delete_orphan_audio(session) == 0


def test_one_folder_that_cannot_be_removed_does_not_stop_the_others(
    session, owner, template, audio_dir, monkeypatch, caplog
):
    stuck = deleted_meeting_folder(session, audio_dir, owner, template)
    other = deleted_meeting_folder(session, audio_dir, owner, template)
    real = pipeline.shutil.rmtree

    def rmtree(path):
        if path == stuck:
            raise PermissionError("no")
        real(path)

    monkeypatch.setattr(pipeline.shutil, "rmtree", rmtree)
    assert pipeline.delete_orphan_audio(session) == 1
    assert stuck.exists() and not other.exists()
    assert f"meeting {stuck.name}: could not remove" in caplog.text


class DownProvider:
    """The audio cleanup must not be able to stop the sweep."""

    def __getattr__(self, name):
        raise RuntimeError("provider down")


def test_the_workers_hourly_jobs_sweep_left_behind_folders(session, owner, template, audio_dir):
    folder = deleted_meeting_folder(session, audio_dir, owner, template)
    worker.hourly_jobs(session, datetime.now(UTC), provider=DownProvider())
    assert not folder.exists()
