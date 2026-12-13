"""
Share wire fixtures and command execution between project clients.

The invented payloads are independent of production models. The caller
provides a temporary project path and owns its lifetime.
"""

import json
import os
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import UUID


CLAIM: dict[str, object] = {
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
OBJECTION: dict[str, object] = {
    "target": "inference",
    "reason": "One visitor can account for more than one recorded entry.",
    "evidence": {
        "source": "Example library counting guide",
        "version": "June edition",
        "locator": "Section 3, paragraph 1",
        "text": "Count each entry, including a return after lunch.",
    },
}


def run_cli(
    action: str, project: Path, payload: str | bytes | dict[str, object] | None = None,
    *,
    project_id: str | None = None,
) -> subprocess.CompletedProcess[bytes]:
    """
    Run a single project command with disposable inputs and no interactive I/O.

    The caller owns the workspace path. Each invocation gets a fresh home and
    temporary directory. Removing the input file before the next invocation
    ensures a later read cannot recover evidence from that file.

    Parameters
    ----------
    action : str
        One of create, add-project, list, claim, object or show.
    project : pathlib.Path
        Absolute project file path in an existing pytest temporary directory.
    payload : str or bytes or dict of str to object or None, optional
        The project name for create or add-project. For claim or object, pass a dictionary
        or raw JSON bytes to preserve duplicate keys. For show, pass
        "--recover" to allow rollback, an invalid option to test refusal
        or None for a read-only request.
    project_id : str, optional
        Select a saved project by UUID. Omit for a single project.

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
        args = [sys.executable, "-B", "-m", "continuum.app.projects", action, str(project)]
        if isinstance(payload, (dict, bytes)):
            source = Path(home) / "review input.json"
            if isinstance(payload, dict):
                payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            source.write_bytes(payload)
            args.append(str(source))
        elif payload is not None:
            args.append(payload)
        if project_id is not None:
            args.extend(("--project", project_id))
        return subprocess.run(
            args,
            cwd=Path(__file__).resolve().parents[1],
            env={"HOME": home, "TMPDIR": home, "PATH": os.defpath, "PYTHONUTF8": "1"},
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=15,
        )


def successful_cli(
    action: str, project: Path, payload: str | dict[str, object] | None = None,
    *,
    project_id: str | None = None,
) -> dict[str, object]:
    """
    Require a single JSON response and verify every field of a new record.

    For writes the CLI supplies a version 4 UUID. A legacy passage becomes
    a one-element array and an omitted counterclaim is null. All submitted
    text and passage order must survive exactly. The caller compares the
    history returned by show with the previously accepted records.

    Parameters
    ----------
    action : str
        One of create, add-project, claim, object or show.
    project : pathlib.Path
        Absolute project path owned by the calling test.
    payload : str or dict of str to object or None, optional
        Name, record without an ID or "--recover" for explicit rollback.
        Defaults to None for a read-only history request.
    project_id : str, optional
        Select a saved project by UUID. Omit for a single project.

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
    result = run_cli(action, project, payload, project_id=project_id)
    assert result.returncode == 0, result.stderr
    record = json.loads(result.stdout)
    assert isinstance(record, dict)
    if payload is not None and action != "show":
        fields = {"name": payload} if isinstance(payload, str) else dict(payload)
        if isinstance(fields.get("evidence"), dict):
            fields["evidence"] = [fields["evidence"]]
        if action == "object":
            fields.setdefault("counterclaim_id", None)
        return check_created(record, fields)
    return record


def check_created(record: object, fields: dict[str, object]) -> dict[str, object]:
    """
    Verify the generated identity and exact public response of either client.

    Parameters
    ----------
    record : object
        Decoded JSON result.
    fields : dict of str to object
        Expected fields in their public output format, excluding the new ID.

    Returns
    -------
    dict of str to object
        Original result with the new ID for subsequent requests.

    Raises
    ------
    AssertionError
        The server or command lost a field or failed to assign a UUID4.
    ValueError
        The returned ID is malformed.
    """
    assert isinstance(record, dict)
    identity = record.get("id")
    assert isinstance(identity, str) and UUID(identity).version == 4
    assert record == {"id": identity, **fields}
    return record
