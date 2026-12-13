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

import json
import os
from pathlib import Path
from secrets import token_urlsafe

import pytest
from fastapi.testclient import TestClient
from httpx2 import Response

from continuum.app.bootstrap import create_app
from tests.project_support import CLAIM, OBJECTION, check_created, run_cli, successful_cli


_NAME = {"name": "Register 8731"}
_ROLL = {
    "source": "Guest register 8731",
    "version": "May",
    "locator": "Totals",
    "text": "  Neuf visiteurs distincts.\r\n",
}


def _client(path: Path) -> TestClient:
    """
    Build one authorized in-process client for the test host.

    Parameters
    ----------
    path : pathlib.Path
        SQLite location owned by this test.

    Returns
    -------
    TestClient
        Use as a context manager to start and stop the application.
    """
    token = token_urlsafe(32)
    return TestClient(create_app(path, token=token), headers={"Authorization": f"Bearer {token}"})


def _created(response: Response, fields: dict[str, object]) -> dict[str, object]:
    """
    Check a newly assigned record against the expected wire representation.

    Parameters
    ----------
    response : httpx2.Response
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
    return check_created(response.json(), fields)


def _refused(response: Response, status: int, *private: object) -> None:
    """
    Require an error with a safe diagnostic and no submitted record.

    Parameters
    ----------
    response : httpx2.Response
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
    with _client(tmp_path / "other.sqlite3") as other:
        sibling = _created(other.post("/project", json=_NAME), _NAME)
        separate = {"project": sibling, "claims": [], "objections": []}
        with _client(path) as client:
            project = _created(client.post("/project", json=_NAME), _NAME)
            assert project["id"] != sibling["id"]
            entry = {**CLAIM, "evidence": [CLAIM["evidence"], _ROLL]}
            claim = _created(client.post("/project/claims", json=entry), entry)
            original = {"project": project, "claims": [claim], "objections": []}
            assert _history(client) == original
            assert successful_cli("show", path) == original

            alternative = successful_cli(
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
                **OBJECTION,
                "claim_id": claim["id"],
                "counterclaim_id": alternative["id"],
                "evidence": [_ROLL, OBJECTION["evidence"]],
            }
            objection = _created(client.post("/project/objections", json=challenge), challenge)
            expected = {**paired, "objections": [objection]}
            assert _history(client) == expected
        assert _history(other) == separate
    assert successful_cli("show", path) == expected
    with _client(path) as reopened:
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
    sibling = successful_cli("create", other, _NAME["name"])
    foreign = successful_cli("claim", other, CLAIM)
    with _client(path) as client:
        _refused(client.get("/project"), 404)
        _refused(client.post("/project/claims", json=CLAIM), 404)
        assert not path.exists()
        project = _created(client.post("/project", json=_NAME), _NAME)
        local = _created(
            client.post("/project/claims", json=CLAIM),
            {**CLAIM, "evidence": [CLAIM["evidence"]]},
        )
        original = {"project": project, "claims": [local], "objections": []}
        _refused(client.post("/project", json=_NAME), 409)
        _refused(client.post("/project/claims", json=local), 409, local["id"])
        valid = {**OBJECTION, "claim_id": local["id"]}
        for changes, status in (
            ({"claim_id": foreign["id"]}, 404),
            ({"counterclaim_id": foreign["id"]}, 404),
            ({"counterclaim_id": local["id"]}, 422),
            ({"target": "component-8731"}, 422),
            ({"evidence": []}, 422),
            ({"id": local["id"]}, 409),
        ):
            refused = client.post("/project/objections", json={**valid, **changes})
            _refused(refused, status, foreign["id"], local["id"], OBJECTION["reason"])
        assert _history(client) == original
        objection = _created(
            client.post("/project/objections", json=valid),
            {**valid, "counterclaim_id": None, "evidence": [OBJECTION["evidence"]]},
        )
        assert _history(client) == {**original, "objections": [objection]}
    assert successful_cli("show", other) == {"project": sibling, "claims": [foreign], "objections": []}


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
    with _client(path) as client:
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

    Returns
    -------
    None
        Check both responses and restore the file mode after inspection.

    Raises
    ------
    AssertionError
        The status, disclosure boundary or committed history changed.
    OSError
        The file cannot be read or its permissions cannot be restored.
    """
    path = tmp_path / "local-8731.sqlite3"
    with _client(path) as client:
        _created(client.post("/project", json=_NAME), _NAME)
        claim = _created(client.post("/project/claims", json=CLAIM),
                         {**CLAIM, "evidence": [CLAIM["evidence"]]})
        original = _history(client)
    payload = {**OBJECTION, "claim_id": claim["id"]}
    data, mode = path.read_bytes(), path.stat().st_mode
    try:
        path.chmod(0o400)
        if os.access(path, os.W_OK):
            pytest.skip("This account can write to a file with mode 0400.")
        with _client(path) as client:
            assert _history(client) == original
            for endpoint, record in (("claims", CLAIM), ("objections", payload)):
                response = client.post(f"/project/{endpoint}", json=record)
                _refused(response, 500, path, claim["id"])
            assert _history(client) == original
            assert path.read_bytes() == data
    finally:
        path.chmod(mode)


def test_project_access_requires_host_authorization(tmp_path: Path) -> None:
    """
    Refuse unauthorized operations without revealing or changing a project.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty directory for the host's project and test files.

    Returns
    -------
    None
        Verify refusal before creation and after a legitimate claim is saved.

    Raises
    ------
    AssertionError
        An untrusted client saw a record, changed the file or got a data error.
    """
    path = tmp_path / "private.sqlite3"
    for invalid in ("", "short", "x" * 31 + " ", "λ" * 32):
        with pytest.raises(ValueError):
            create_app(path, token=invalid)
    token = token_urlsafe(32)
    with TestClient(create_app(path, token=token)) as client:
        response = client.post("/project", json=_NAME)
        assert response.status_code == 401
        assert not path.exists()
        successful_cli("create", path, _NAME["name"])
        claim = successful_cli("claim", path, CLAIM)
        before = path.read_bytes()
        for method, route in (
            ("GET", "/projects"),
            ("POST", "/projects"),
            ("GET", "/project"),
            ("POST", "/project"),
            ("POST", "/project/claims"),
            ("POST", "/project/objections"),
        ):
            denied = client.request(method, route, headers={"Authorization": "Bearer rejected"})
            _refused(denied, 401, claim["id"], "rejected")
            assert denied.headers["WWW-Authenticate"] == "Bearer"
        assert path.read_bytes() == before
    with _client(path) as restarted:
        _refused(restarted.get("/project", headers={"Authorization": f"Bearer {token}"}), 401, token)
        assert _history(restarted)["claims"] == [claim]
        _refused(restarted.post("/project/claims", content="private 8731"), 415)
        assert path.read_bytes() == before


def test_project_diagnostics_stay_on_project_routes(tmp_path: Path) -> None:
    """
    Leave failures from other resources to their own handlers.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Directory for the prospective project.

    Returns
    -------
    None
        Check project input guidance and an unrelated failure in one app.

    Raises
    ------
    AssertionError
        A different route receives a project response or a bad name creates a file.
    """
    path = tmp_path / "unused.sqlite3"
    token = token_urlsafe(32)
    app = create_app(path, token=token)

    @app.get("/other")
    def other() -> None:
        """
        Exercise an unrelated failure in the shared application.

        Raises
        ------
        ValueError
            The other feature failed internally.
        """
        raise ValueError("Other feature failed")

    with TestClient(app, headers={"Authorization": f"Bearer {token}"}) as client:
        _refused(client.post("/project", json={"name": " "}), 422)
        with pytest.raises(ValueError, match="Other feature failed"):
            client.get("/other")
        assert not path.exists()


def test_same_file_scope_survives_reopen(tmp_path: Path) -> None:
    """
    Separate equally named projects across clients using one workspace.

    Parameters
    ----------
    tmp_path : pathlib.Path
        Empty directory for a local workspace and disposable CLI input.

    Returns
    -------
    None
        A restarted server and fresh processes inspect both histories.

    Raises
    ------
    AssertionError
        Selection is ambiguous, a foreign link commits or records leak.
    OSError, ValueError
        Fixture creation or JSON decoding fails.
    """
    path = tmp_path / "shared.sqlite3"
    with _client(path) as client:
        first = _created(client.post("/project", json=_NAME), _NAME)
        second = _created(client.post("/projects", json=_NAME), _NAME)
        assert first["id"] != second["id"]
        assert client.get("/projects").json() == [first, second]
        _refused(client.get("/project"), 409)
        _refused(client.post("/project/claims", json=CLAIM), 409)
        left = {"project_id": str(first["id"])}
        right = {"project_id": str(second["id"])}
        _refused(client.get("/project?project_id=private-8731"), 422)
        _refused(client.get("/project", params={"project_id": [first["id"], second["id"]]}), 422)
        _refused(client.get("/project?project_id=00000000-0000-0000-0000-000000000000"), 404)
        local = successful_cli("claim", path, CLAIM, project_id=left["project_id"])
        foreign = _created(
            client.post("/project/claims", params=right, json=CLAIM),
            {**CLAIM, "evidence": [CLAIM["evidence"]]},
        )
        for change in ({"claim_id": foreign["id"]}, {"counterclaim_id": foreign["id"]}):
            body = {**OBJECTION, "claim_id": local["id"], **change}
            _refused(client.post("/project/objections", params=left, json=body), 404)
        assert run_cli("show", path).returncode == 2
    with _client(path) as reopened:
        assert json.loads(run_cli("list", path).stdout) == [first, second]
        for params, project, claim in ((left, first, local), (right, second, foreign)):
            expected = {"project": project, "claims": [claim], "objections": []}
            assert reopened.get("/project", params=params).json() == expected
            assert successful_cli("show", path, project_id=params["project_id"]) == expected
        third = successful_cli("add-project", path, "Third")
        assert reopened.get("/projects").json() == [first, second, third]
        copied = {**local, "conclusion": "The count is uncertain.", "evidence": [_ROLL]}
        assert reopened.post("/project/claims", params=right, json=copied).status_code == 201
        challenge = {
            **OBJECTION,
            "claim_id": foreign["id"],
            "counterclaim_id": copied["id"],
            "evidence": [_ROLL, OBJECTION["evidence"], _ROLL],
        }
        _refused(reopened.post("/project/objections", json=challenge), 409)
        assert run_cli("object", path, challenge).returncode == 2
        saved = successful_cli("object", path, challenge, project_id=right["project_id"])
        _refused(reopened.post("/project/objections", params=right, json=saved), 409)
    with _client(path) as restarted:
        for selector, expected in (
            (left, {"project": first, "claims": [local], "objections": []}),
            (right, {"project": second, "claims": [foreign, copied], "objections": [saved]}),
        ):
            assert restarted.get("/project", params=selector).json() == expected
            assert successful_cli("show", path, project_id=selector["project_id"]) == expected
