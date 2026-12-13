"""
Check application storage ownership against real SQLite files.

Use the application HTTP lifespan and an independent reader. Failures after
an intermediate write must roll back every participating operation.
"""

from contextlib import closing
from pathlib import Path
from secrets import token_urlsafe
import sqlite3
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.exc import InvalidRequestError

from continuum.app.bootstrap import create_app
from continuum.app.db import database, mappings
from continuum.app.db.errors import InvalidDatabase
from continuum.app.projects import open_project
from continuum.app.projects.db import repository, schema
from continuum.app.projects.errors import UnknownClaim
from continuum.libs.projects.models import Claim, Objection, Project
from tests.project_support import CLAIM, OBJECTION, successful_cli


def test_one_owner_fresh_sessions_and_atomic_rollback(tmp_path: Path) -> None:
    """
    Roll back a project and claim when the last link fails.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty directory for one workspace.

    Returns
    -------
    None
        Both engines are disposed at shutdown. A new process reopens only
        the earlier committed project.

    Raises
    ------
    AssertionError
        Registry, session lifetime, constraints or transactional isolation fail.
    ValueError, OSError
        The initial workspace or an independent read failed.
    """
    path = tmp_path / "trial.sqlite3"
    with TestClient(create_app(path, token=token_urlsafe(32))) as client:
        service = client.app_state["projects"]
        assert not path.exists()
        kept = service.create("Trial")
        owner = service.database
        disposed = []
        for engine in (owner.reader, owner.writer):
            event.listen(engine, "engine_disposed", disposed.append)
        for table in (schema.project, schema.claim, schema.objection):
            assert table.metadata is mappings.metadata
        pending = Project(name=kept.name)
        claim = Claim.model_validate(CLAIM)
        invalid = Objection.model_validate(
            {**OBJECTION, "claim_id": claim.id, "counterclaim_id": uuid4()}
        )
        with pytest.raises(UnknownClaim):
            with owner.transaction(write=True) as writer:
                repository.insert_project(writer, pending)
                repository.append(writer, claim, pending.id)
                assert repository.load(writer, pending.id).claims == (claim,)
                repository.append(writer, invalid, pending.id)
        assert not writer.in_transaction()
        with owner.transaction() as reader:
            assert reader is not writer
            assert repository.projects(reader) == (kept,)
        assert not reader.in_transaction()
        with pytest.raises(InvalidRequestError):
            reader.connection()
        assert not disposed
    assert len(disposed) == 2 and set(disposed) == {owner.reader, owner.writer}
    assert successful_cli("show", path) == {
        "project": kept.model_dump(mode="json"),
        "claims": [],
        "objections": [],
    }


def test_reserved_writer_leaves_a_readable_snapshot(tmp_path: Path) -> None:
    """
    Preserve committed data while a competing writer holds a reservation.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty directory for the application database.

    Returns
    -------
    None
        An independent read confirms the write timed out without committing.

    Raises
    ------
    AssertionError
        A reader is blocked, the writer succeeds or its failure is misclassified.
    sqlite3.Error, OSError, ValueError
        Fixture preparation, reservation or reopening failed.
    """
    path = tmp_path / "locked.sqlite3"
    token = token_urlsafe(32)
    headers = {"Authorization": f"Bearer {token}"}
    with TestClient(create_app(path, token=token), headers=headers) as client:
        assert client.post("/project", json={"name": "One"}).status_code == 201
        with closing(sqlite3.connect(path)) as holder:
            holder.execute("BEGIN IMMEDIATE")
            assert client.get("/project").status_code == 200
            assert client.post("/projects", json={"name": "Two"}).status_code == 503
    with open_project(path) as reopened:
        assert [project.name for project in reopened.list_projects()] == ["One"]


def test_database_refuses_foreign_schema_before_lending_writer(tmp_path: Path) -> None:
    """
    Deny a writer access to an unrelated SQLite file even without a repository.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty directory for the disposable foreign file.

    Returns
    -------
    None
        The owner must refuse before any caller SQL and leave every byte intact.

    Raises
    ------
    AssertionError
        A writer reaches the transaction body or changes the file.
    sqlite3.Error, OSError
        Preparation or inspection of the independent fixture failed.
    """
    path = tmp_path / "other.sqlite3"
    with closing(sqlite3.connect(path)) as connection:
        connection.execute("CREATE TABLE log (line TEXT)")
    before = path.read_bytes()
    with database(path) as owner:
        with pytest.raises(InvalidDatabase):
            with owner.transaction(write=True):
                pytest.fail("A caller received a writer on a foreign file")
    assert path.read_bytes() == before


def test_failed_creation_never_publishes_a_partial_file(tmp_path: Path) -> None:
    """
    Discard a staged workspace on failure and respect occupied companion names.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory initially containing no workspace or journal.

    Returns
    -------
    None
        A failed first write leaves the directory empty. A pre-existing
        journal remains untouched when the caller later tries to create.

    Raises
    ------
    AssertionError
        A partial workspace becomes visible or a journal changes.
    OSError, ValueError
        Creation failed outside the expected refusal.
    """
    path = tmp_path / "trial.sqlite3"
    with database(path) as owner:
        with pytest.raises(UnknownClaim):
            with owner.provision() as writer:
                pending = Project(name="Trial")
                repository.insert_project(writer, pending)
                challenge = Objection.model_validate({**OBJECTION, "claim_id": uuid4()})
                repository.append(writer, challenge, pending.id)
        assert not list(tmp_path.iterdir())
    journal = path.with_name(path.name + "-journal")
    journal.write_bytes(b"keep this journal")
    with open_project(path) as service:
        with pytest.raises(FileExistsError):
            service.create("Trial")
    assert not path.exists()
    assert journal.read_bytes() == b"keep this journal"


def test_workspace_checks_stored_counterclaim_before_uuid_decoding(tmp_path: Path) -> None:
    """
    Refuse a raw counterclaim key that would normalize to an existing UUID.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Temporary directory for a workspace with one linked objection.

    Returns
    -------
    None
        A fresh read refuses the altered link without modifying the file.

    Raises
    ------
    AssertionError
        SQLite accepts the altered reference or it reaches a client.
    sqlite3.Error, OSError, ValueError
        Creating or inspecting the original history failed.
    """
    path = tmp_path / "links.sqlite3"
    with open_project(path) as service:
        service.create("Trial")
        original = service.add_claim(Claim.model_validate(CLAIM))
        rival = service.add_claim(Claim.model_validate({**CLAIM, "id": UUID(int=0xCD)}))
        challenge = Objection.model_validate(
            {**OBJECTION, "claim_id": original.id, "counterclaim_id": rival.id}
        )
        service.add_objection(challenge)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("UPDATE objection SET counterclaim_id = upper(counterclaim_id)")
        assert db.execute("PRAGMA foreign_key_check").fetchone() is not None
    before = path.read_bytes()
    with open_project(path) as reopened:
        with pytest.raises(InvalidDatabase):
            reopened.load()
    assert path.read_bytes() == before
