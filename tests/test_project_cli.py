"""
Check project persistence and objection scope through the command line.

Each command starts a new Python interpreter. The only persistent input
between commands is the project file under pytest's temporary directory.
The expected records come from invented public examples, independent of
the project's model and storage implementations.

Examples
--------
Run from the repository root with the project dependencies installed.

    python -B -m pytest -p no:cacheprovider -q tests/test_project_cli.py
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID


_CLAIM: dict[str, object] = {
    "premise": "The reading room recorded 18 entries.",
    "inference": "Each entry represents a different visitor.",
    "conclusion": "Eighteen people visited the reading room.",
    "evidence": {
        "source": "Example library register",
        "version": "May edition",
        "locator": "Page 2, row 8",
        "text": "  Salle de lecture — entrées\nTotal: 18  ",
    },
}
_OBJECTION: dict[str, object] = {
    "target": "inference",
    "reason": "One visitor can account for more than one recorded entry.",
    "evidence": {
        "source": "Example library counting guide",
        "version": "June edition",
        "locator": "Section 3, paragraph 1",
        "text": "Count each entry, including a return after lunch.",
    },
}


def _run(
    action: str, project: Path, payload: str | bytes | dict[str, object] | None = None
) -> subprocess.CompletedProcess[bytes]:
    """
    Run a single project command with disposable inputs and no interactive I/O.

    The caller owns the project path. Each invocation gets a fresh home and
    temporary directory. Removing the input file before the next invocation
    ensures a later read cannot recover evidence from that file.

    Parameters
    ----------
    action : str
        One of the public commands create, claim, object or show.
    project : pathlib.Path
        Absolute project file path in an existing pytest temporary directory.
    payload : str or bytes or dict of str to object or None, optional
        The project name for create. For claim or object, pass a dictionary
        or raw JSON bytes to preserve duplicate keys. The default is None
        for show, which takes no additional argument.

    Returns
    -------
    subprocess.CompletedProcess of bytes
        Exit status and separate standard output and error streams. A refused
        command returns its status to the caller for inspection.

    Raises
    ------
    OSError
        The temporary input, interpreter or cleanup operation failed.
    TypeError
        The supplied fixture cannot be encoded as JSON.
    ValueError
        The supplied fixture contains a circular reference.
    subprocess.TimeoutExpired
        The command exceeded 15 seconds. Its project may have changed.
    """
    with TemporaryDirectory(dir=project.parent) as home:
        args = [sys.executable, "-B", "-m", "continuum.project", action, str(project)]
        if isinstance(payload, (dict, bytes)):
            source = Path(home) / "review input.json"
            if isinstance(payload, dict):
                payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            source.write_bytes(payload)
            args.append(str(source))
        elif payload is not None:
            args.append(payload)
        return subprocess.run(
            args,
            cwd=Path(__file__).resolve().parents[1],
            env={"HOME": home, "TMPDIR": home, "PATH": os.defpath, "PYTHONUTF8": "1"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
        )


def _success(
    action: str, project: Path, payload: str | dict[str, object] | None = None
) -> dict[str, object]:
    """
    Require a single JSON response and verify every field of a new record.

    For writes the CLI supplies a version 4 UUID. All caller-supplied values,
    including whitespace in passages, must survive exactly. The caller checks
    the complete history returned by show against previously accepted records.

    Parameters
    ----------
    action : str
        Successful create, claim, object or show command to exercise.
    project : pathlib.Path
        Absolute project path owned by the calling test.
    payload : str or dict of str to object or None, optional
        Name or record without an ID. Defaults to None for a history read.

    Returns
    -------
    dict of str to object
        Decoded project, claim, objection or history from standard output.

    Raises
    ------
    AssertionError
        A command failed, the response changed the supplied record or
        the generated identifier is missing or has the wrong version.
    TypeError
        The supplied fixture cannot be encoded as JSON.
    ValueError
        The fixture contains a circular reference, standard output is
        invalid JSON or the generated ID is malformed.
    OSError, subprocess.TimeoutExpired
        Local execution failed. A write may have committed before failure.
    """
    result = _run(action, project, payload)
    assert result.returncode == 0, result.stderr
    record = json.loads(result.stdout)
    assert isinstance(record, dict)
    if payload is not None:
        identity = record.get("id")
        assert isinstance(identity, str)
        assert UUID(identity).version == 4
        fields = {"name": payload} if isinstance(payload, str) else payload
        assert record == {"id": identity, **fields}
    return record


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
    project = _success("create", path, "Reading room")
    claim = _success("claim", path, _CLAIM)
    original = {"project": project, "claims": [claim], "objections": []}
    assert _success("show", path) == original

    objection = _success("object", path, {**_OBJECTION, "claim_id": claim["id"]})
    assert len({project["id"], claim["id"], objection["id"]}) == 3
    assert _success("show", path) == {**original, "objections": [objection]}


def test_escaped_duplicate_passage_key_preserves_history(tmp_path: Path) -> None:
    """
    Reject two different passages under the same decoded JSON field name.

    The second spelling uses a JSON Unicode escape. A dictionary fixture
    would discard the duplicate before it reached the CLI. Neither passage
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
    project = _success("create", path, "Reading room")
    claim = _success("claim", path, _CLAIM)
    objection = _success("object", path, {**_OBJECTION, "claim_id": claim["id"]})
    original = {"project": project, "claims": [claim], "objections": [objection]}
    assert _success("show", path) == original
    ambiguous = (
        rb'{"premise":"The room opened.","inference":"Entries were possible.",'
        rb'"conclusion":"The room was available.","evidence":{"source":"Opening log",'
        rb'"version":"1","locator":"Row 2","text":"Open","t\u0065xt":"Closed"}}'
    )
    refused = _run("claim", path, ambiguous)
    assert _success("show", path) == original
    assert refused.returncode == 2
    assert refused.stdout == b""
    assert refused.stderr.strip()
    assert b"Traceback" not in refused.stderr


def test_invalid_target_and_foreign_claim_preserve_history(tmp_path: Path) -> None:
    """
    Refuse an invalid target and a valid claim ID from a different project.

    Both projects have the same name and identical claim text but distinct
    objections. Each refusal must exit with status 2, no output record and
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
    project = _success("create", first, "Reading room")
    sibling = _success("create", second, "Reading room")
    claim = _success("claim", first, _CLAIM)
    other = _success("claim", second, _CLAIM)
    assert project["id"] != sibling["id"]
    assert claim["id"] != other["id"]
    correction = _success(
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
    counterexample = _success(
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
    assert _success("show", first) == original
    assert _success("show", second) == separate
    challenge = {**_OBJECTION, "claim_id": claim["id"]}

    invalid = {**challenge, "target": "evidence"}
    for path, payload in ((first, invalid), (second, challenge)):
        refused = _run("object", path, payload)
        assert refused.returncode == 2
        assert refused.stdout == b""
        assert refused.stderr.strip()
        assert b"Traceback" not in refused.stderr
        assert _success("show", first) == original
        assert _success("show", second) == separate

    accepted = _success("object", first, challenge)
    assert _success("show", first) == {**original, "objections": [correction, accepted]}
    assert _success("show", second) == separate
