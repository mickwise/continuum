"""
Exercise the public project models and SQLite store with invented clock records.

The expected histories use fixed UUIDs, distinct passage versions and exact
whitespace. Each persistence test writes only under a pytest temporary path.
No command-line parser, network service or private research record is used.

Notes
-----
The SQLite backup API provides a second reader of committed data without
assuming the names of tables, columns or indexes. Insertion order applies
separately to claims and objections. No global timeline is inferred.

Examples
--------
Run ``python -B -m pytest -q tests/test_project_store.py`` from the repository
root with the project's test dependencies.
"""

from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
from threading import Barrier
from uuid import UUID

import pytest
from pydantic import BaseModel, ValidationError

from continuum.app.bootstrap import open_project
from continuum.app.errors import RecordConflict
from continuum.project.models import Claim, History, Objection, Passage, Project


_NAME = "  Clock display  "
_PROJECT = {"id": UUID(int=70, version=4), "name": _NAME}
_LOG = {
    "source": "  Cafe\u0301 clock  ",
    "version": " first ",
    "locator": " page 1, row 2 ",
    "text": '  "Start"\t12:00\r\n{{ end }}\n',
}
_NOTE = {
    **_LOG,
    "version": " second ",
    "text": "  Operator’s note\nThe dial was still.\t",
}
_FIRST = {
    "id": UUID(int=90, version=4),
    "premise": "  The display read noon. ",
    "inference": " A reading implies movement.\n",
    "conclusion": " The clock ran. ",
    "evidence": (_LOG,),
}
_SECOND = {
    **_FIRST,
    "id": UUID(int=10, version=4),
    "premise": "The dial was still.",
    "inference": "A still hand indicates a stopped clock.",
    "conclusion": "The clock stopped.",
    "evidence": (_NOTE,),
}
_THIRD = {
    **_FIRST,
    "id": UUID(int=40, version=4),
    "inference": "One reading records only a display value.",
    "conclusion": "The clock's running state is unknown.",
}
_CHALLENGE = {
    "id": UUID(int=80, version=4),
    "claim_id": _FIRST["id"],
    "target": "premise",
    "reason": "  The operator recorded a motionless dial.\n",
    "evidence": (_NOTE,),
}
_REPLY = {
    **_CHALLENGE,
    "id": UUID(int=50, version=4),
    "claim_id": _SECOND["id"],
    "target": "inference",
    "reason": "One observation gives no duration.",
    "evidence": (_LOG,),
}
_LIMIT = {
    **_CHALLENGE,
    "id": UUID(int=60, version=4),
    "target": "conclusion",
    "reason": "A reading cannot establish that the clock ran.",
}


@pytest.fixture
def populated(tmp_path: Path) -> tuple[Path, History]:
    """
    Save one known claim and one objection through the public store.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty case directory managed by pytest.

    Returns
    -------
    tuple of pathlib.Path and History
        Project file and its expected initial history, constructed from
        submitted values independently of the store's read path.

    Raises
    ------
    AssertionError
        A write failed to return the committed record.
    """
    path = tmp_path / "clock.sqlite3"
    with open_project(path) as service:
        project = service.create(_NAME)
        claim = Claim.model_validate(_FIRST)
        objection = Objection.model_validate(_CHALLENGE)
        assert service.add_claim(claim) == claim
        assert service.add_objection(objection) == objection
    return path, History(project=project, claims=(claim,), objections=(objection,))


def test_reopen_preserves_order_and_exact_evidence(populated: tuple[Path, History]) -> None:
    """
    Recover interleaved records from the original and a committed SQLite copy.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Temporary file and expected first claim and objection.

    Returns
    -------
    None
        Both reads must preserve the complete submitted records, including
        nonmonotonic UUIDs, all three targets, version changes and whitespace.
        Sorting objections by claim would move the middle objection.

    Raises
    ------
    AssertionError
        A write or either read changed a field or order.
    """
    path, initial = populated
    with open_project(path) as service:
        assert service.load() == initial
        service.add_claim(Claim.model_validate(_SECOND))
        service.add_objection(Objection.model_validate(_REPLY))
        service.add_claim(Claim.model_validate(_THIRD))
        service.add_objection(Objection.model_validate(_LIMIT))

    copy = path.with_name("reopened.sqlite3")
    with (
        closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as source,
        closing(sqlite3.connect(copy)) as destination,
    ):
        source.backup(destination)

    expected = {
        "project": {"id": initial.project.id, "name": _NAME},
        "claims": (_FIRST, _SECOND, _THIRD),
        "objections": (_CHALLENGE, _REPLY, _LIMIT),
    }
    for database in (copy, path):
        with open_project(database) as service:
            history = service.load()
        assert isinstance(history, History)
        assert history.model_dump(exclude_none=True) == expected


@pytest.mark.parametrize(
    ("model", "fields"),
    [
        (Project, _PROJECT),
        (Passage, _LOG),
        (Claim, _FIRST),
        (Objection, _CHALLENGE),
        (History, {"project": _PROJECT, "claims": (_FIRST,), "objections": (_CHALLENGE,)}),
    ],
    ids=["project", "passage", "claim", "objection", "history"],
)
def test_frozen_closed_records(model: type[BaseModel], fields: dict[str, object]) -> None:
    """
    Check the submitted fields against each public record contract.

    Parameters
    ----------
    model : type of pydantic.BaseModel
        Public project record type under test.
    fields : dict of str to object
        Valid original inputs including every required field.

    Returns
    -------
    None
        Required omissions, nulls, empty or whitespace-only text, extra keys
        and writes to validated attributes must all fail validation.

    Raises
    ------
    AssertionError
        Validation changed a submitted value.
    """
    record = model.model_validate(fields)
    assert record.model_dump(exclude_none=True) == fields
    with pytest.raises(ValidationError):
        model.model_validate({**fields, "unrecognized": "value"})
    for key, value in fields.items():
        with pytest.raises(ValidationError):
            setattr(record, key, value)
        if key != "id":
            with pytest.raises(ValidationError):
                model.model_validate({k: v for k, v in fields.items() if k != key})
        with pytest.raises(ValidationError):
            model.model_validate({**fields, key: None})
        if isinstance(value, str):
            for blank in ("", " \n\t\u2003"):
                with pytest.raises(ValidationError):
                    model.model_validate({**fields, key: blank})


def test_fresh_identifiers_and_closed_targets() -> None:
    """
    Construct independent records from identical fields without supplied IDs.

    Returns
    -------
    None
        Each new project, claim and objection needs a distinct UUID4.
        An unknown component must fail before it can be used as a target.

    Raises
    ------
    AssertionError
        An omitted ID produced the wrong UUID version or a repeated ID.
    """
    ids: list[UUID] = []
    for model, fields in ((Project, _PROJECT), (Claim, _FIRST), (Objection, _CHALLENGE)):
        values = {key: value for key, value in fields.items() if key != "id"}
        ids.extend(model.model_validate(values).id for _ in range(2))
    assert all(isinstance(value, UUID) and value.version == 4 for value in ids)
    assert len(set(ids)) == 6
    with pytest.raises(ValidationError):
        Objection.model_validate({**_CHALLENGE, "target": "evidence"})


def test_history_rechecks_identity_and_membership() -> None:
    """
    Validate a history supplied directly to the model without using the store.

    Returns
    -------
    None
        A duplicate identity within or across record types and a well-formed
        objection to an absent claim must all be refused.
    """
    project = Project(name=_NAME)
    claim = Claim.model_validate(_FIRST)
    challenge = Objection.model_validate(_CHALLENGE)
    duplicate = Objection.model_validate({**_CHALLENGE, "id": project.id})
    foreign = Objection.model_validate(_REPLY)
    for claims, objections in (
        ((claim, claim), ()),
        ((claim,), (challenge, challenge)),
        ((claim,), (duplicate,)),
        ((claim,), (foreign,)),
    ):
        with pytest.raises(ValidationError):
            History(project=project, claims=claims, objections=objections)


def test_same_name_does_not_share_claims(populated: tuple[Path, History]) -> None:
    """
    Reject an objection addressed to a claim owned by a namesake project.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Original file and expected records to keep intact.

    Returns
    -------
    None
        The two IDs must differ. Both complete histories must survive the
        refused write, and the receiving file must still accept a local link.

    Raises
    ------
    AssertionError
        Project identities, names or saved records differ from expectations.
    """
    path, first = populated
    other = path.with_name("other.sqlite3")
    with open_project(path) as service, open_project(other) as sibling:
        second = sibling.create(_NAME)
        assert isinstance(second, Project)
        assert second.name == first.project.name == _NAME
        assert second.id != first.project.id
        assert sibling.load() == History(project=second, claims=(), objections=())
        claim = Claim.model_validate(_SECOND)
        sibling.add_claim(claim)
        foreign = Objection.model_validate(_LIMIT)
        with pytest.raises(ValueError):
            sibling.add_objection(foreign)
        assert sibling.load() == History(project=second, claims=(claim,), objections=())
        assert service.load() == first
        local = Objection.model_validate(_REPLY)
        sibling.add_objection(local)
        assert sibling.load() == History(project=second, claims=(claim,), objections=(local,))
        assert service.load() == first


def test_duplicate_ids_cannot_replace_history(populated: tuple[Path, History]) -> None:
    """
    Try reusing one ID of each kind with a different submitted record.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Temporary store containing a project, claim and objection.

    Returns
    -------
    None
        A changed claim or objection must raise ValueError for each collision,
        including collisions across types. No rejected write may alter history.

    Raises
    ------
    AssertionError
        A rejected write changed the original snapshot.
    """
    path, initial = populated
    target = Claim.model_validate(_SECOND)
    with open_project(path) as service:
        service.add_claim(target)
        expected = History(
            project=initial.project,
            claims=(*initial.claims, target),
            objections=initial.objections,
        )
        for previous in (initial.project, initial.claims[0], initial.objections[0]):
            claim = Claim.model_validate({**_THIRD, "id": previous.id})
            objection = Objection.model_validate({**_REPLY, "id": previous.id})
            with pytest.raises(ValueError):
                service.add_claim(claim)
            assert service.load() == expected
            with pytest.raises(ValueError):
                service.add_objection(objection)
            assert service.load() == expected


def test_only_local_claim_ids_can_be_addressed(populated: tuple[Path, History]) -> None:
    """
    Distinguish a valid claim link from other valid UUIDs.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Temporary project with one claim and an existing objection.

    Returns
    -------
    None
        A missing UUID, project ID or objection ID must fail without adding
        a row or consuming the new objection's ID. A valid retry must succeed.

    Raises
    ------
    AssertionError
        A refused reference affected the original history or valid retry.
    """
    path, expected = populated
    with open_project(path) as service:
        for key in (UUID(int=99, version=4), expected.project.id, expected.objections[0].id):
            objection = Objection.model_validate({**_LIMIT, "claim_id": key})
            with pytest.raises(ValueError):
                service.add_objection(objection)
            assert service.load() == expected
        accepted = Objection.model_validate(_LIMIT)
        service.add_objection(accepted)
        assert service.load() == History(
            project=expected.project,
            claims=expected.claims,
            objections=(*expected.objections, accepted),
        )


def test_store_revalidates_unchecked_copies(populated: tuple[Path, History]) -> None:
    """
    Submit frozen model copies containing unvalidated updates.

    Pydantic's model_copy accepts updates without validation. The original
    records here have fresh IDs so a collision cannot mask invalid evidence
    or an unknown target.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Temporary file and original records whose history must survive.

    Returns
    -------
    None
        The store must refuse both malformed copies and preserve all rows.

    Raises
    ------
    AssertionError
        The history changed after either rejection.
    """
    path, expected = populated
    claim = Claim.model_validate(_SECOND)
    blank = claim.evidence[0].model_copy(update={"text": " "})
    malformed = claim.model_copy(update={"evidence": blank})
    objection = Objection.model_validate(_LIMIT).model_copy(update={"target": "evidence"})
    with open_project(path) as service:
        with pytest.raises(ValueError):
            service.add_claim(malformed)
        assert service.load() == expected
        with pytest.raises(ValueError):
            service.add_objection(objection)
        assert service.load() == expected


def test_create_preserves_existing_files(populated: tuple[Path, History]) -> None:
    """
    Refuse to replace a populated project or an unrelated existing file.

    Parameters
    ----------
    populated : tuple of pathlib.Path and History
        Original project with prior evidence, in a disposable directory.

    Returns
    -------
    None
        A blank name cannot publish a file. A second creation must leave
        the existing project identity and history unchanged.
        Occupied empty files and arbitrary file contents must survive intact.

    Raises
    ------
    AssertionError
        Creation changed existing project records or unrelated file bytes.
    """
    path, expected = populated
    unused = path.with_name("unused")
    with open_project(unused) as service:
        with pytest.raises(ValueError):
            service.create(" \t")
    assert not unused.exists()
    with open_project(path) as service:
        with pytest.raises(FileExistsError):
            service.create("Replacement")
        assert service.load() == expected
    for name, content in (("empty", b""), ("notes", b"keep this note\n")):
        existing = path.with_name(name)
        existing.write_bytes(content)
        with open_project(existing) as service:
            with pytest.raises(FileExistsError):
                service.create("Replacement")
        assert existing.read_bytes() == content


def test_absent_files_stay_absent(tmp_path: Path) -> None:
    """
    Exercise all non-creation operations on an absent path.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty case directory managed by pytest.

    Returns
    -------
    None
        Every call must fail and leave the path absent, including attempts
        to add a valid record through a SQLite connection.

    Raises
    ------
    AssertionError
        An operation created a previously missing file.
    """
    path = tmp_path / "absent.sqlite3"
    claim = Claim.model_validate(_FIRST)
    objection = Objection.model_validate(_CHALLENGE)
    with open_project(path) as service:
        with pytest.raises(ValueError):
            service.load()
        assert not path.exists()
        with pytest.raises(ValueError):
            service.add_claim(claim)
        assert not path.exists()
        with pytest.raises(ValueError):
            service.add_objection(objection)
        assert not path.exists()


@pytest.mark.parametrize("future", [False, True], ids=["foreign", "future"])
def test_unsupported_sqlite_format_remains_untouched(tmp_path: Path, future: bool) -> None:
    """
    Refuse a foreign SQLite database or an unrecognized project version.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Disposable directory for one unsupported SQLite fixture.
    future : bool
        True selects an otherwise valid project with a future user version.
        False selects a database created by another application.

    Returns
    -------
    None
        Each operation must raise ValueError for an unsupported format.
        No operation may initialize project tables or replace the file.

    Raises
    ------
    AssertionError
        The original SQLite file changed during an unsupported operation.
    """
    path = tmp_path / "unsupported.sqlite3"
    claim = Claim.model_validate(_SECOND)
    objection = Objection.model_validate(_CHALLENGE)
    if future:
        with open_project(path) as service:
            service.create(_NAME)
            service.add_claim(Claim.model_validate(_FIRST))
    with closing(sqlite3.connect(path)) as database:
        if future:
            database.execute("PRAGMA user_version = 2147483647")
        else:
            database.execute("CREATE TABLE clock_readings (value TEXT)")
    original = path.read_bytes()
    with open_project(path) as service:
        with pytest.raises(ValueError):
            service.load()
        assert path.read_bytes() == original
        with pytest.raises(ValueError):
            service.add_claim(claim)
        assert path.read_bytes() == original
        with pytest.raises(ValueError):
            service.add_objection(objection)
        assert path.read_bytes() == original


def test_competing_writers_share_one_id_namespace(tmp_path: Path) -> None:
    """
    Commit one of two competing records even across different tables.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Fresh directory shared by concurrent service calls.

    Returns
    -------
    None
        A cold read verifies the winner and the original claim.

    Raises
    ------
    AssertionError
        More or fewer than one writer committed, or prior data changed.
    """
    path = tmp_path / "race.sqlite3"
    first = Claim.model_validate(_FIRST)
    claim = Claim.model_validate(_SECOND)
    objection = Objection.model_validate({**_CHALLENGE, "id": claim.id})
    ready = Barrier(2, timeout=10)

    def append(record: Claim | Objection) -> bool:
        """Race a claim or objection against another use of its identifier."""
        ready.wait()
        try:
            if isinstance(record, Claim):
                service.add_claim(record)
            else:
                service.add_objection(record)
        except RecordConflict:
            return False
        return True

    with open_project(path) as service:
        project = service.create(_NAME)
        service.add_claim(first)
        with ThreadPoolExecutor(max_workers=2) as workers:
            won, challenged = workers.map(append, (claim, objection))
    assert won != challenged
    with open_project(path) as reopened:
        assert reopened.load() == History(
            project=project,
            claims=(first, claim) if won else (first,),
            objections=(objection,) if challenged else (),
        )
