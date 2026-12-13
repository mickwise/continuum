"""
Exercise the project HTTP interface and CLI against the same local files.

TestClient runs each FastAPI lifespan in process. No server or network
connection is needed. The public CLI runs in a fresh interpreter. Expected
records come from invented inputs and the returned UUIDs, independently
of the application's models, service and storage code. Only pytest's
temporary directories receive project files.

Examples
--------
Run from the repository root with the test dependencies installed.

    python -B -m pytest -p no:cacheprovider -q tests/test_project_api.py
"""

import os
from pathlib import Path
from uuid import UUID

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from continuum.app.api import create_app
from tests.test_project_cli import _CLAIM, _OBJECTION, _success


_NAME = {"name": "Register 8731"}
_ROLL = {
    "source": "Guest register 8731",
    "version": "May",
    "locator": "Totals",
    "text": "  Neuf visiteurs distincts.\r\n",
}


def _created(response: Response, fields: dict[str, object]) -> dict[str, object]:
    """
    Check a newly assigned record against the expected wire representation.

    Parameters
    ----------
    response : httpx.Response
        Completed POST request with no client-supplied record identity.
    fields : dict of str to object
        Expected public fields after normalization, excluding the new ID.

    Returns
    -------
    dict of str to object
        Saved record including its generated UUID, for later comparisons.

    Raises
    ------
    AssertionError
        Creation failed, a field changed or the ID is not a UUID4.
    ValueError
        The response contains malformed JSON or an invalid UUID.
    """
    assert response.status_code == 201
    record = response.json()
    assert isinstance(record, dict)
    identity = record.get("id")
    assert isinstance(identity, str) and UUID(identity).version == 4
    assert record == {"id": identity, **fields}
    return record


def _refused(response: Response, status: int, *private: object) -> None:
    """
    Require an error with a safe diagnostic and no submitted record.

    Parameters
    ----------
    response : httpx.Response
        Completed request made with synthetic private markers.
    status : int
        Expected HTTP status of the refusal.
    *private : object
        Additional identifiers or text that must be absent from the detail.

    Returns
    -------
    None
        Checks the decoded response without changing the project.

    Raises
    ------
    AssertionError
        The status, error shape or privacy boundary is incorrect.
    ValueError
        The response is not valid JSON.
    """
    assert response.status_code == status
    body = response.json()
    assert isinstance(body, dict) and set(body) == {"detail"}
    detail = body["detail"]
    assert isinstance(detail, str) and detail.strip()
    for marker in ("8731", "Traceback", *private):
        assert str(marker) not in detail


def _history(client: TestClient) -> dict[str, object]:
    """
    Fetch one complete public snapshot from an active application.

    Parameters
    ----------
    client : fastapi.testclient.TestClient
        Open client bound to an existing project in its own lifespan.

    Returns
    -------
    dict of str to object
        Project, claims and objections for comparison with submitted records.

    Raises
    ------
    AssertionError
        The server did not return a JSON object with status 200.
    ValueError
        The response is not valid JSON.
    """
    response = client.get("/project")
    assert response.status_code == 200
    history = response.json()
    assert isinstance(history, dict)
    return history


def test_late_counterclaim_crosses_transports_and_lifespans(tmp_path: Path) -> None:
    """
    Read a competing CLI claim in an open API client before its next write.

    Both apps have the same display name. Only the first sees the later
    claim and the API objection linking the two arguments. The two evidence
    lists deliberately place their shared passage at opposite ends. A CLI
    read after shutdown and a new app must recover the exact same records.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for two disposable SQLite projects.

    Returns
    -------
    None
        Both clients shut down after the complete histories are checked.

    Raises
    ------
    AssertionError
        A write, link, ordering, visibility or isolation check fails.
    ValueError
        A response is malformed or contains an invalid identifier.
    OSError, subprocess.TimeoutExpired
        CLI execution failed. An earlier operation may have committed.
    """
    path = tmp_path / "counts.sqlite3"
    with TestClient(create_app(tmp_path / "other.sqlite3")) as other:
        sibling = _created(other.post("/project", json=_NAME), _NAME)
        separate = {"project": sibling, "claims": [], "objections": []}
        with TestClient(create_app(path)) as client:
            project = _created(client.post("/project", json=_NAME), _NAME)
            assert project["id"] != sibling["id"]
            entry = {**_CLAIM, "evidence": [_CLAIM["evidence"], _ROLL]}
            claim = _created(client.post("/project/claims", json=entry), entry)
            original = {"project": project, "claims": [claim], "objections": []}
            assert _history(client) == original
            assert _success("show", path) == original

            alternative = _success(
                "claim",
                path,
                {
                    "premise": "Nine different names appear in the register.",
                    "inference": "Everyone signed once under their own name.",
                    "conclusion": "Nine people visited.",
                    "evidence": _ROLL,
                },
            )
            paired = {**original, "claims": [claim, alternative]}
            assert _history(client) == paired
            assert _history(other) == separate
            challenge = {
                **_OBJECTION,
                "claim_id": claim["id"],
                "counterclaim_id": alternative["id"],
                "evidence": [_ROLL, _OBJECTION["evidence"]],
            }
            objection = _created(client.post("/project/objections", json=challenge), challenge)
            expected = {**paired, "objections": [objection]}
            assert _history(client) == expected
        assert _history(other) == separate
    assert _success("show", path) == expected
    with TestClient(create_app(path)) as reopened:
        assert _history(reopened) == expected


def test_refused_links_and_conflicts_leave_both_projects_intact(tmp_path: Path) -> None:
    """
    Reject nonlocal links and identity collisions without consuming a write.

    A missing file must stay absent until creation. A claim in a namesake
    project cannot be the target or counterclaim here. After the refusals,
    a legitimate objection with a single legacy passage must still succeed.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for two isolated, same-named projects.

    Returns
    -------
    None
        The local history gains only the valid objection. Its sibling
        retains the originally submitted claim.

    Raises
    ------
    AssertionError
        A refusal leaks input, returns the wrong status or changes history.
    ValueError
        A response contains invalid JSON or a malformed UUID.
    OSError, subprocess.TimeoutExpired
        CLI setup failed. The temporary sibling may already exist.
    """
    path = tmp_path / "local-8731.sqlite3"
    other = tmp_path / "other-8731.sqlite3"
    sibling = _success("create", other, _NAME["name"])
    foreign = _success("claim", other, _CLAIM)
    with TestClient(create_app(path)) as client:
        _refused(client.get("/project"), 404)
        _refused(client.post("/project/claims", json=_CLAIM), 404)
        assert not path.exists()
        project = _created(client.post("/project", json=_NAME), _NAME)
        local = _created(
            client.post("/project/claims", json=_CLAIM),
            {**_CLAIM, "evidence": [_CLAIM["evidence"]]},
        )
        original = {"project": project, "claims": [local], "objections": []}
        _refused(client.post("/project", json=_NAME), 409)
        _refused(client.post("/project/claims", json=local), 409, local["id"])
        valid = {**_OBJECTION, "claim_id": local["id"]}
        for changes, status in (
            ({"claim_id": foreign["id"]}, 404),
            ({"counterclaim_id": foreign["id"]}, 404),
            ({"counterclaim_id": local["id"]}, 422),
            ({"target": "component-8731"}, 422),
            ({"evidence": []}, 422),
            ({"id": local["id"]}, 409),
        ):
            refused = client.post("/project/objections", json={**valid, **changes})
            _refused(refused, status, foreign["id"], local["id"], _OBJECTION["reason"])
        assert _history(client) == original
        objection = _created(
            client.post("/project/objections", json=valid),
            {**valid, "counterclaim_id": None, "evidence": [_OBJECTION["evidence"]]},
        )
        assert _history(client) == {**original, "objections": [objection]}
    assert _success("show", other) == {"project": sibling, "claims": [foreign], "objections": []}


def test_duplicate_keys_reach_validation_before_json_collapse(tmp_path: Path) -> None:
    """
    Reject duplicate names even inside a passage in a JSON array.

    The escaped spelling decodes to the same field name. Either value
    alone is valid, so silently taking one would create a project or claim.
    Submit original bytes to avoid discarding duplicates in the client.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Pytest-owned directory for a disposable project.

    Returns
    -------
    None
        The duplicate name leaves no file. The duplicate passage leaves
        the later, correctly created project empty.

    Raises
    ------
    AssertionError
        A duplicate is accepted, private input escapes or history changes.
    ValueError
        A response is malformed or contains an invalid identifier.
    """
    path = tmp_path / "keys-8731.sqlite3"
    headers = {"Content-Type": "application/json"}
    duplicate = rb'{"name":"West 8731","n\u0061me":"East 8731"}'
    ambiguous = (
        rb'{"premise":"A book arrived.","inference":"It was shelved.",'
        rb'"conclusion":"The book is available.","evidence":[{"source":"Shelf",'
        rb'"version":"2","locator":"A","text":"In 8731","t\u0065xt":"Out 8731"}]}'
    )
    with TestClient(create_app(path)) as client:
        _refused(client.post("/project", content=duplicate, headers=headers), 422)
        assert not path.exists()
        project = _created(client.post("/project", json=_NAME), _NAME)
        _refused(client.post("/project/claims", content=ambiguous, headers=headers), 422)
        assert _history(client) == {"project": project, "claims": [], "objections": []}


def test_readonly_project_remains_visible_on_failed_appends(tmp_path: Path) -> None:
    """
    Keep an existing read-only project distinct from a missing project.

    Create a real database and remove write permission after saving a claim.
    A fresh client can still read the history. Neither append may report a
    missing project, leak the path or change a single stored byte.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Private directory supplied by pytest.

    Raises
    ------
    AssertionError
        The status, disclosure boundary or committed history changed.
    OSError
        The file cannot be read or its permissions cannot be restored.
    """
    path = tmp_path / "local-8731.sqlite3"
    with TestClient(create_app(path)) as client:
        _created(client.post("/project", json=_NAME), _NAME)
        claim = _created(client.post("/project/claims", json=_CLAIM),
                         {**_CLAIM, "evidence": [_CLAIM["evidence"]]})
        original = _history(client)
    payload = {**_OBJECTION, "claim_id": claim["id"]}
    data, mode = path.read_bytes(), path.stat().st_mode
    try:
        path.chmod(0o400)
        if os.access(path, os.W_OK):
            pytest.skip("This account can write to a file with mode 0400.")
        with TestClient(create_app(path)) as client:
            assert _history(client) == original
            for endpoint, record in (("claims", _CLAIM), ("objections", payload)):
                response = client.post(f"/project/{endpoint}", json=record)
                _refused(response, 500, path, claim["id"])
            assert _history(client) == original
            assert path.read_bytes() == data
    finally:
        path.chmod(mode)
