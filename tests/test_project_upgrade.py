"""
Check the v1 SQLite upgrade against a fixed export from PR head 287fb65.

The old writer created the original clock records. Its SQLite dump supplies
the schema, including whitespace in sqlite_schema, and the stored passage
objects. No current application code generates the legacy file. Pytest
owns each temporary project. Readers and writers use the public service.

Notes
-----
Version 1 stores one passage per record. Version 2 adds the optional
objection-to-counterclaim relation. A read, recovery inspection or rejected
write must preserve the original file. A successful append must preserve
the old evidence and publish the new relation in the same commit.

Examples
--------
Run ``python -B -m pytest -q tests/test_project_upgrade.py`` from the
repository root with the project's test dependencies.
"""

from contextlib import closing
from pathlib import Path
import sqlite3
from uuid import UUID

import pytest

from continuum.app.db.errors import InvalidDatabase
from continuum.app.projects import open_project
from continuum.app.projects.errors import LegacyProject, RecordConflict, UnknownClaim
from continuum.libs.projects.models import Claim, History, Objection, Passage, Project
from tests.project_support import successful_cli


_V1_SCHEMA = (
    "PRAGMA application_id = 1129598288;\n"
    "PRAGMA user_version = 1;\n"
    "CREATE TABLE claim (\n"
    "\tordinal INTEGER NOT NULL, \n"
    "\tid CHAR(32) NOT NULL, \n"
    "\tpremise TEXT NOT NULL, \n"
    "\tinference TEXT NOT NULL, \n"
    "\tconclusion TEXT NOT NULL, \n"
    "\tevidence JSON NOT NULL, \n"
    "\tPRIMARY KEY (ordinal), \n"
    "\tUNIQUE (id)\n"
    ");\n"
    "CREATE TABLE objection (\n"
    "\tordinal INTEGER NOT NULL, \n"
    "\tid CHAR(32) NOT NULL, \n"
    "\tclaim_id CHAR(32) NOT NULL, \n"
    "\ttarget TEXT NOT NULL, \n"
    "\treason TEXT NOT NULL, \n"
    "\tevidence JSON NOT NULL, \n"
    "\tPRIMARY KEY (ordinal), \n"
    "\tUNIQUE (id), \n"
    "\tFOREIGN KEY(claim_id) REFERENCES claim (id)\n"
    ");\n"
    "CREATE TABLE project (\n"
    "\tslot INTEGER NOT NULL CHECK (slot = 1), \n"
    "\tid CHAR(32) NOT NULL, \n"
    "\tname TEXT NOT NULL, \n"
    "\tPRIMARY KEY (slot), \n"
    "\tUNIQUE (id)\n"
    ");\n"
    "CREATE INDEX ix_objection_claim_id ON objection (claim_id);\n"
)
_V1_PASSAGE = (
    r'{"source": "Clock log", "version": "1", "locator": "Line 1", '
    r'"text": "  Entr\u00e9es: 18\r\n"}'
)
_LOG = Passage(source="Clock log", version="1", locator="Line 1", text="  Entrées: 18\r\n")
_COUNT = Passage(source="Count sheet", version="2", locator="Line 7", text="17 distinct labels")
_FIRST = Claim(
    id=UUID(int=33),
    premise="18 entries",
    inference="One entry per clock",
    conclusion="18 clocks",
    evidence=(_LOG,),
)
_SECOND = Claim(
    id=UUID(int=22),
    premise="18 entries",
    inference="One repeat",
    conclusion="17 clocks",
    evidence=(_LOG,),
)
_PRIOR = Objection(
    id=UUID(int=44),
    claim_id=_FIRST.id,
    target="inference",
    reason="No clock labels",
    evidence=(_LOG,),
)
_ORIGINAL = History(
    project=Project(id=UUID("fff325ae-db0f-4762-a055-194e3a2a0182"), name="Clock register"),
    claims=(_FIRST, _SECOND),
    objections=(_PRIOR,),
)
_LINK = Objection(
    id=UUID(int=55),
    claim_id=_FIRST.id,
    counterclaim_id=_SECOND.id,
    target="conclusion",
    reason="The count sheet distinguishes the repeated entry.",
    evidence=(_COUNT, _LOG),
)


@pytest.fixture
def legacy(tmp_path: Path) -> Path:
    """
    Restore a closed v1 project from the previous SQLite format.

    The schema and raw evidence are independent of both the current writer
    and the model instances used for comparison. UUIDs follow SQLite's old
    unhyphenated spelling. No connection survives the fixture setup.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private directory created and removed by pytest for this test.

    Returns
    -------
    pathlib.Path
        Local v1 file containing two claims and one unlinked objection.

    Raises
    ------
    sqlite3.Error
        Fixture creation failed. Pytest still owns the temporary files.
    """
    path = tmp_path / "clock-v1.sqlite3"
    with closing(sqlite3.connect(path)) as db, db:
        db.executescript(_V1_SCHEMA)
        db.execute("INSERT INTO project VALUES (1, 'fff325aedb0f4762a055194e3a2a0182', 'Clock register')")
        db.executemany(
            "INSERT INTO claim VALUES (?, ?, '18 entries', ?, ?, ?)",
            [
                (1, "00000000000000000000000000000021", "One entry per clock", "18 clocks", _V1_PASSAGE),
                (2, "00000000000000000000000000000016", "One repeat", "17 clocks", _V1_PASSAGE),
            ],
        )
        db.execute(
            "INSERT INTO objection VALUES (1, '0000000000000000000000000000002c', "
            "'00000000000000000000000000000021', 'inference', 'No clock labels', ?)",
            (_V1_PASSAGE,),
        )
    return path


def test_inspection_preserves_old_file(legacy: Path) -> None:
    """
    Read single-passage evidence without migrating an idle v1 file.

    Parameters
    ----------
    legacy : pathlib.Path
        Closed original project owned by this test.

    Returns
    -------
    None
        Ordinary and explicit recovery reads must expose the same typed
        records and leave the original bytes intact.

    Raises
    ------
    AssertionError
        Either read changed the file, lost a record or altered a passage.
    OSError
        The fixture bytes could not be read.
    """
    before = legacy.read_bytes()
    with open_project(legacy) as service:
        assert service.load() == _ORIGINAL
        assert legacy.read_bytes() == before
        assert service.load(recover=True) == _ORIGINAL
        assert service.list_projects() == (_ORIGINAL.project,)
        with pytest.raises(LegacyProject):
            service.add_project("Another")
    assert legacy.read_bytes() == before


@pytest.mark.parametrize("conflict", [False, True], ids=["missing-counterclaim", "duplicate-id"])
def test_rejected_first_append_keeps_version_one(legacy: Path, conflict: bool) -> None:
    """
    Refuse a broken relation or duplicate ID without publishing an upgrade.

    The missing counterclaim case names a valid primary claim and a fresh
    objection ID. A partial write could otherwise leave a plain objection
    or install v2 even though the competing claim was absent.

    Parameters
    ----------
    legacy : pathlib.Path
        Closed v1 project in a pytest-owned directory.
    conflict : bool
        Reuse the previous objection ID when true. Otherwise supply an
        absent competing claim ID.

    Returns
    -------
    None
        The error identifies the faulty reference or ID, the original
        bytes survive and a fresh service still reads all v1 data.

    Raises
    ------
    AssertionError
        The file or the reloaded history changed after rejection.
    OSError
        The fixture could not be read.
    """
    before = legacy.read_bytes()
    change = {"id": _PRIOR.id} if conflict else {"counterclaim_id": UUID(int=77)}
    invalid = Objection.model_validate({**_LINK.model_dump(), **change})
    with open_project(legacy) as service:
        with pytest.raises(RecordConflict if conflict else UnknownClaim):
            service.add_objection(invalid)
    assert legacy.read_bytes() == before
    with open_project(legacy) as reopened:
        assert reopened.load() == _ORIGINAL


def test_first_append_persists_relation_and_passages(legacy: Path) -> None:
    """
    Commit a linked objection and reopen the project in a separate service.

    The counterclaim comes from the original file. Its UUID sorts before the
    primary claim's UUID. The objection's passages use a different order
    from the order in which those sources first appeared.

    Parameters
    ----------
    legacy : pathlib.Path
        Disposable project with two claims and a prior objection.

    Returns
    -------
    None
        Require a committed v2 file, an intact SQLite relation, old fields
        in original order and both new passages in submitted order.
        A later version 2 append must survive a fresh CLI read.

    Raises
    ------
    AssertionError
        The result, version, relation or reopened history was incorrect.
    sqlite3.Error
        The independent read-only check failed.
    OSError, ValueError
        The CLI or application could not reopen the upgraded fixture.
    """
    with open_project(legacy) as service:
        assert service.add_objection(_LINK) == _LINK
    with closing(sqlite3.connect(f"{legacy.as_uri()}?mode=ro", uri=True)) as db:
        assert db.execute("PRAGMA user_version").fetchone() == (2,)
        assert db.execute("PRAGMA application_id").fetchone() == (1129598288,)
        assert db.execute("SELECT count(*) FROM objection_counterclaim").fetchone() == (1,)
        assert db.execute("PRAGMA foreign_key_check").fetchall() == []
        assert db.execute("SELECT evidence FROM objection WHERE ordinal = 1").fetchone() == (
            _V1_PASSAGE,
        )
    with open_project(legacy) as reopened:
        with pytest.raises(LegacyProject):
            reopened.add_project("Another")
        expected = History(
            project=_ORIGINAL.project,
            claims=(_FIRST, _SECOND),
            objections=(_PRIOR, _LINK),
        )
        assert reopened.load(project_id=_ORIGINAL.project.id) == expected
        later = _SECOND.model_copy(update={"id": UUID(int=66)})
        reopened.add_claim(later)
    assert successful_cli("show", legacy) == {
        **expected.model_dump(mode="json"),
        "claims": [item.model_dump(mode="json") for item in (_FIRST, _SECOND, later)],
    }


def test_incomplete_legacy_schema_cannot_upgrade(legacy: Path) -> None:
    """
    Refuse a file claiming version 1 after its claim lookup index is lost.

    Parameters
    ----------
    legacy : pathlib.Path
        Test project whose original secondary index may be removed.

    Returns
    -------
    None
        A read or append must report an invalid project. Neither operation
        may silently repair the schema or change the saved records.

    Raises
    ------
    AssertionError
        The unsupported file changed during validation.
    sqlite3.Error, OSError
        Fixture damage or inspection failed.
    """
    with closing(sqlite3.connect(legacy)) as db:
        db.execute("DROP INDEX ix_objection_claim_id")
    before = legacy.read_bytes()
    with open_project(legacy) as service:
        with pytest.raises(InvalidDatabase):
            service.load()
        with pytest.raises(InvalidDatabase):
            service.add_objection(_LINK)
    assert legacy.read_bytes() == before


def test_invalid_legacy_evidence_blocks_upgrade(legacy: Path) -> None:
    """
    Refuse to upgrade a file whose existing citation cannot be read.

    Parameters
    ----------
    legacy : pathlib.Path
        Disposable version 1 file with a structurally valid schema.

    Returns
    -------
    None
        The failed append leaves the format and prior data byte-identical.

    Raises
    ------
    AssertionError
        An unreadable history is upgraded or the objection is saved.
    sqlite3.Error, OSError
        The damaged fixture could not be prepared or inspected.
    """
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute("UPDATE claim SET evidence = '[]' WHERE ordinal = 1")
    before = legacy.read_bytes()
    with open_project(legacy) as service:
        with pytest.raises(InvalidDatabase):
            service.load()
        with pytest.raises(InvalidDatabase):
            service.add_objection(_LINK)
    assert legacy.read_bytes() == before


def test_broken_raw_reference_cannot_upgrade(legacy: Path) -> None:
    """
    Refuse a version 1 link that matches only after UUID decoding.

    Parameters
    ----------
    legacy : pathlib.Path
        Standalone fixture with a restored objection using uppercase hex.

    Returns
    -------
    None
        The unrelated append and the subsequent inspection both fail.
        The version 1 file remains byte-identical.

    Raises
    ------
    AssertionError
        The fixture does not have a broken SQLite link or the upgrade commits.
    sqlite3.Error, OSError
        Preparing or inspecting the restored file failed.
    """
    key = UUID(int=0xAB)
    with closing(sqlite3.connect(legacy)) as db, db:
        db.execute("PRAGMA foreign_keys = OFF")
        db.execute("UPDATE claim SET id = ? WHERE ordinal = 1", (key.hex,))
        db.execute("UPDATE objection SET claim_id = ?", (key.hex.upper(),))
        assert db.execute("PRAGMA foreign_key_check").fetchall() == [("objection", 1, "claim", 0)]
    before = legacy.read_bytes()
    with open_project(legacy) as service:
        with pytest.raises(InvalidDatabase):
            service.add_claim(_SECOND.model_copy(update={"id": UUID(int=88)}))
    assert legacy.read_bytes() == before
    with open_project(legacy) as reopened:
        with pytest.raises(InvalidDatabase):
            reopened.load()
