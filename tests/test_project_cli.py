"""
Check project persistence, linked arguments and refusals through the CLI.

Each command starts a new Python interpreter. Only the SQLite project
and its recovery journal persist between commands in pytest's temporary
directory. The expected records come from invented public examples,
independent of the project's model and storage implementations.

Examples
--------
Run from the repository root with the project dependencies installed.

    python -B -m pytest -p no:cacheprovider -q tests/test_project_cli.py
"""

import json
import os
import sqlite3
import subprocess
import sys
from contextlib import closing
from pathlib import Path
from textwrap import dedent

import pytest

from tests.project_support import CLAIM, OBJECTION, run_cli, successful_cli


def _refusal(
    action: str, project: Path, payload: str | bytes | dict[str, object] | None = None
) -> bytes:
    """
    Require a private diagnostic and no result from a rejected command.

    Parameters
    ----------
    action : str
        Public command invoked in an isolated interpreter.
    project : pathlib.Path
        Caller-owned temporary project path, possibly absent.
    payload : str or bytes or dict of str to object or None, optional
        Input for the selected command, omitted by default for plain show.

    Returns
    -------
    bytes
        Nonempty standard error for further checks by the caller.

    Raises
    ------
    AssertionError
        The status differs from 2, a result was printed or the diagnostic
        includes a traceback or a private filename.
    OSError, subprocess.TimeoutExpired
        The command could not finish. The caller checks persistent state.
    TypeError, ValueError
        The fixture could not be encoded as JSON.
    """
    result = run_cli(action, project, payload)
    assert result.returncode == 2
    assert result.stdout == b""
    assert result.stderr.strip()
    assert b"Traceback" not in result.stderr
    assert os.fsencode(project.name) not in result.stderr
    assert b"review input.json" not in result.stderr
    return result.stderr


def test_reopen_claim_with_a_later_objection(tmp_path: Path) -> None:
    """
    Preserve an original citation and a later challenge to its inference.

    A reader first reopens the claim without any objection. After a second
    passage challenges the inference, a fresh read must show both passages
    verbatim and the objection must point to the claim's generated ID.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Isolated directory supplied and managed by pytest for this project.

    Returns
    -------
    None
        The test leaves the synthetic project in the pytest directory.

    Raises
    ------
    AssertionError
        A record is missing, changed, linked incorrectly or shares an ID.
    ValueError
        A command emitted invalid JSON or a malformed UUID.
    OSError, subprocess.TimeoutExpired
        The local command failed to run or timed out. The temporary
        project may contain a partial history.
    """
    path = tmp_path / "Reading room.sqlite3"
    project = successful_cli("create", path, "Reading room")
    claim = successful_cli("claim", path, CLAIM)
    original = {"project": project, "claims": [claim], "objections": []}
    assert successful_cli("show", path) == original

    objection = successful_cli("object", path, {**OBJECTION, "claim_id": claim["id"]})
    assert len({project["id"], claim["id"], objection["id"]}) == 3
    assert successful_cli("show", path) == {**original, "objections": [objection]}


def test_reopen_competing_claim_with_ordered_passages(tmp_path: Path) -> None:
    """
    Link a challenge to a different cited claim and preserve passage order.

    The entry count and the guest list support different interpretations.
    Both the original claim and the objection cite multiple passages. A
    new process must find both arguments, the two distinct links and the
    exact submitted passages in each record's own order.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for a disposable register.

    Returns
    -------
    None
        The final read checks the complete synthetic history.

    Raises
    ------
    AssertionError
        An append fails, a passage moves or a link points to the wrong claim.
    ValueError
        A command emitted invalid JSON or a malformed identifier.
    OSError, subprocess.TimeoutExpired
        A subprocess or its temporary input failed. Earlier writes may remain.
    """
    path = tmp_path / "counts.sqlite3"
    project = successful_cli("create", path, "Visitor counts")
    roll = {
        "source": "Example guest list",
        "version": "May edition",
        "locator": "Totals",
        "text": "  Nine distinct visitors signed in.\r\n",
    }
    entries = successful_cli("claim", path, {**CLAIM, "evidence": [CLAIM["evidence"], roll]})
    visitors = successful_cli(
        "claim",
        path,
        {
            "premise": "Nine names appear on the guest list.",
            "inference": "Every visitor signed in exactly once.",
            "conclusion": "Nine people visited the reading room.",
            "evidence": [roll],
        },
    )
    challenge = successful_cli(
        "object",
        path,
        {
            **OBJECTION,
            "claim_id": entries["id"],
            "counterclaim_id": visitors["id"],
            "evidence": [roll, OBJECTION["evidence"]],
        },
    )
    assert entries["id"] != visitors["id"]
    assert successful_cli("show", path) == {
        "project": project,
        "claims": [entries, visitors],
        "objections": [challenge],
    }


def test_show_recovers_interrupted_append(tmp_path: Path) -> None:
    """
    Require explicit rollback after an interrupted claim append.

    A writer spills dirty pages before exiting without a commit. SQLite
    must confirm that its rollback journal is hot. A read-only request
    must leave it intact and recommend explicit recovery. Recovery must
    preserve both committed records and never create a missing project.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for the disposable project and journal.

    Returns
    -------
    None
        The recovered history is checked again in a fresh process.

    Raises
    ------
    AssertionError
        The spill, guidance or history is incorrect, or a file was created.
    ValueError
        A successful command emitted invalid JSON or a malformed UUID.
    OSError, sqlite3.Error, subprocess.SubprocessError
        Local execution or inspection failed. A hot journal may remain.
    """
    path = tmp_path / "interrupted.sqlite3"
    project = successful_cli("create", path, "Reading room")
    claim = successful_cli("claim", path, CLAIM)
    objection = successful_cli("object", path, {**OBJECTION, "claim_id": claim["id"]})
    original = {"project": project, "claims": [claim], "objections": [objection]}
    size = path.stat().st_size
    writer = dedent("""
        import os
        import sqlite3
        import sys
        import uuid

        db = sqlite3.connect(sys.argv[1])
        db.execute("PRAGMA journal_mode=DELETE")
        db.execute("PRAGMA cache_size=3")
        db.execute("PRAGMA cache_spill=ON")
        db.execute("BEGIN IMMEDIATE")
        db.execute(
            "INSERT INTO claim (project_id, id, premise, inference, conclusion, evidence) "
            "SELECT project_id, ?, ?, inference, conclusion, evidence FROM claim",
            (uuid.uuid4().hex, "x" * 1_048_576),
        )
        os._exit(0)
    """)
    subprocess.run([sys.executable, "-I", "-B", "-c", writer, str(path)], check=True, timeout=15)
    assert path.stat().st_size > size
    journal = path.with_name(path.name + "-journal")
    before = journal.read_bytes()
    assert len(before) > 512
    with closing(sqlite3.connect(f"{path.as_uri()}?mode=ro", uri=True)) as db:
        with pytest.raises(sqlite3.OperationalError) as error:
            db.execute("PRAGMA schema_version")
        assert error.value.sqlite_errorcode == sqlite3.SQLITE_READONLY_ROLLBACK

    diagnostic = _refusal("show", path)
    assert journal.read_bytes() == before
    assert b"--recover" in diagnostic
    assert b"journal" in diagnostic
    assert successful_cli("show", path, "--recover") == original
    assert successful_cli("show", path) == original

    missing = tmp_path / "absent.sqlite3"
    _refusal("show", missing, "--recover")
    assert not missing.exists()


def test_escaped_duplicate_passage_key_preserves_history(tmp_path: Path) -> None:
    """
    Reject two different passages under the same decoded JSON field name.

    The second spelling uses a JSON Unicode escape. A dictionary fixture
    would discard the duplicate before it reached the CLI. Test both a
    legacy single passage and a passage inside an array. Neither value
    may be selected silently or change the earlier claim and objection.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for the project and disposable input.

    Returns
    -------
    None
        A fresh process verifies the prior history after the refusal.

    Raises
    ------
    AssertionError
        The CLI accepts the duplicate, emits a record or traceback, or
        changes the previously committed history.
    ValueError
        A successful command emitted invalid JSON or a malformed UUID.
    OSError, subprocess.TimeoutExpired
        Fixture preparation or execution failed. The project may have changed.
    """
    path = tmp_path / "register.sqlite3"
    project = successful_cli("create", path, "Reading room")
    claim = successful_cli("claim", path, CLAIM)
    objection = successful_cli("object", path, {**OBJECTION, "claim_id": claim["id"]})
    original = {"project": project, "claims": [claim], "objections": [objection]}
    assert successful_cli("show", path) == original
    passage = (
        rb'{"source":"Opening log","version":"1","locator":"Row 2",'
        rb'"text":"Open","t\u0065xt":"Closed"}'
    )
    for evidence in (passage, b"[" + passage + b"]"):
        ambiguous = (
            rb'{"premise":"The room opened.","inference":"Entries were possible.",'
            rb'"conclusion":"The room was available.","evidence":' + evidence + b"}"
        )
        diagnostic = _refusal("claim", path, ambiguous)
        assert b"Open" not in diagnostic and b"Closed" not in diagnostic
        assert successful_cli("show", path) == original


def test_invalid_target_and_foreign_claim_preserve_history(tmp_path: Path) -> None:
    """
    Reject invalid targets, self-links and links across project boundaries.

    Both projects have the same name and identical claim text but distinct
    objections. Neither claim link can refer to the other project. A claim
    cannot compete with itself. Each refusal must exit with status 2 and
    a diagnostic without a traceback. Both histories must retain their earlier
    objections. A valid challenge must then append to its claim's project.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned temporary directory containing both synthetic projects.

    Returns
    -------
    None
        Both synthetic projects remain in the pytest directory. Only the
        first receives the additional challenge.

    Raises
    ------
    AssertionError
        A refusal breaks the CLI contract, either history changes unexpectedly
        or the valid objection cannot be saved to the intended project.
    ValueError
        A successful command emitted invalid JSON or a malformed UUID.
    OSError, subprocess.TimeoutExpired
        A command could not finish. The temporary projects may have changed.
    """
    first = tmp_path / "first.sqlite3"
    second = tmp_path / "second.sqlite3"
    project = successful_cli("create", first, "Reading room")
    sibling = successful_cli("create", second, "Reading room")
    claim = successful_cli("claim", first, CLAIM)
    other = successful_cli("claim", second, CLAIM)
    assert project["id"] != sibling["id"]
    assert claim["id"] != other["id"]
    correction = successful_cli(
        "object",
        first,
        {
            "claim_id": claim["id"],
            "target": "premise",
            "reason": "The register total was corrected.",
            "evidence": {
                "source": "Example library register",
                "version": "June edition",
                "locator": "Page 2, row 8",
                "text": "Revised entry count: 17.",
            },
        },
    )
    counterexample = successful_cli(
        "object",
        second,
        {
            "claim_id": other["id"],
            "target": "conclusion",
            "reason": "The guest list shows fewer distinct visitors.",
            "evidence": {
                "source": "Example reading room guest list",
                "version": "May edition",
                "locator": "Summary, page 1",
                "text": "Nine distinct visitors signed in.",
            },
        },
    )
    original = {"project": project, "claims": [claim], "objections": [correction]}
    separate = {"project": sibling, "claims": [other], "objections": [counterexample]}
    assert successful_cli("show", first) == original
    assert successful_cli("show", second) == separate
    challenge = {**OBJECTION, "claim_id": claim["id"]}

    for path, payload in (
        (first, {**challenge, "target": "evidence"}),
        (second, challenge),
        (first, {**challenge, "counterclaim_id": claim["id"]}),
        (first, {**challenge, "counterclaim_id": other["id"]}),
    ):
        diagnostic = _refusal("object", path, payload)
        assert str(claim["id"]).encode() not in diagnostic
        assert str(other["id"]).encode() not in diagnostic
        assert successful_cli("show", first) == original
        assert successful_cli("show", second) == separate

    accepted = successful_cli("object", first, challenge)
    assert successful_cli("show", first) == {**original, "objections": [correction, accepted]}
    assert successful_cli("show", second) == separate
