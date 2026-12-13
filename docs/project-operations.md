# Operate the local project service

Use this guide to run the [project example](../continuum/libs/projects/README.md) or connect a trusted local client. Use Python 3.13 in a virtual environment on a local filesystem with SQLite locking and hard links. Install with `python -m pip install .` from the repository root.

## Command line

In Bash or Zsh choose a fresh directory. This example generates disposable records. Keep real projects in a permanent private directory.

```sh
folder="$(mktemp -d)"
db="$folder/notes.sqlite3"
python -m continuum.app.projects create "$db" "Trial timing"
cat > "$folder/claim.json" <<'JSON'
{
  "premise": "The trial started at noon.",
  "inference": "It ran for the entire scheduled hour.",
  "conclusion": "The trial ended at one.",
  "evidence": [
    {"source":"Trial log","version":"1","locator":"Line 1","text":"Start 12:00"},
    {"source":"Schedule","version":"3","locator":"Line 8","text":"Trial 12:00 to 13:00"}
  ]
}
JSON
python -m continuum.app.projects claim "$db" "$folder/claim.json" > "$folder/result.json"
id="$(python -c 'import json,sys; print(json.load(sys.stdin)["id"])' < "$folder/result.json")"
cat > "$folder/objection.json" <<JSON
{
  "claim_id": "$id",
  "target": "inference",
  "reason": "The later log records an early stop.",
  "evidence": [{"source":"Trial log","version":"2","locator":"Line 2","text":"Stop 12:10"}]
}
JSON
python -m continuum.app.projects object "$db" "$folder/objection.json"
python -m continuum.app.projects show "$db"
second="$(python -m continuum.app.projects add-project "$db" "Trial timing" | python -c 'import json,sys; print(json.load(sys.stdin)["id"])')"
python -m continuum.app.projects list "$db"
python -m continuum.app.projects show "$db" --project "$second"
```

The list shows two distinct IDs in creation order. The second history is empty. After adding a second project, supply `--project UUID` to `show`, `claim` and `object`. Omission fails safely when the choice is ambiguous. `create` always requires an unused file. `add-project` requires an existing workspace.

The first history has one claim, two original passages and a separate objection with the later passage. Use the first ID from the list to reopen it with `show "$db" --project UUID`. Success prints one JSON document. Input or storage failures exit 2 with a diagnostic on standard error. Keep input and output private.

## HTTP

The trusted local host chooses one workspace path and generates a fresh token per application instance. Pass an absolute `pathlib.Path` as `path` to the [application factory](../continuum/app/bootstrap.py).

```python
from secrets import token_urlsafe

from continuum.app.bootstrap import create_app

token = token_urlsafe(32)
app = create_app(path, token=token)
```

Run the app on loopback with ASGI lifespan enabled. Give only the intended local client the token over a private channel. Send it on every request as `Authorization: Bearer <token>`. Never log the token or put it in a URL. Missing or incorrect credentials return 401. Restart with a fresh token to revoke access. This grants the client access to every project in the workspace. There are no individual accounts or roles. The CLI relies on local file permissions.

The host uses this guide for the request formats. The local app exposes no OpenAPI or interactive documentation endpoint. Startup sets up access to the chosen path. Only an explicit creation request creates a project. Clients cannot select the file.

| Request | Body | Result |
|---|---|---|
| `POST /project` | `{"name":"Trial timing"}` | 201 and the first project in a fresh file |
| `POST /projects` | `{"name":"Trial timing"}` | 201 and an additional project in an existing workspace |
| `GET /projects` | None | 200 and the project list in creation order |
| `POST /project/claims` | Claim JSON above | 201 and the stored claim |
| `POST /project/objections` | Objection JSON above | 201 and the stored objection |
| `GET /project` | None | 200 and the read-only history |

On `GET /project`, `POST /project/claims` and `POST /project/objections`, append `?project_id=UUID` using an ID from the list. Omit the selector only when exactly one project exists. Repeated or invalid selectors return 422. A missing selection with multiple projects returns 409.

Send UTF-8 JSON with `Content-Type: application/json`. Check the response detail on failure. Check missing files, project IDs or claim IDs on 404, conflicts and recovery on 409, content type on 415, fields on 422, access or storage failures on 500 and lock contention on 503. Read the project before retrying a write whose outcome is unknown.

## Compatibility

Import the [record types](../continuum/libs/projects/models.py) from `continuum.libs.projects.models`. The project commands run under `python -m continuum.app.projects`. These package names replace the earlier development paths. New workspaces use SQLite format 3. The single-project JSON export remains unchanged.

- A project ID is unique within the file. Claim and objection IDs are unique within their project. Supply one to recognize your write across retries, or omit it to generate one. Use an existing claim ID for `claim_id`. An optional `counterclaim_id` links another claim in the same project. Its default is null. Choose `premise`, `inference` or `conclusion` for the target.
- The service accepts one legacy passage object or a nonempty array. Output always uses ordered arrays. Text keeps its whitespace. Blank fields, repeated keys and unknown fields fail validation. Clients expecting a single object must update their readers.
- A version 1 file stays unchanged on read. The first append checks the existing history and upgrades to version 2 in the same transaction. A damaged citation, broken stored reference or rejected append leaves version 1 intact. Back up the closed file before upgrading. Version 2 files remain readable and writable. Versions 1 and 2 remain standalone. Adding a project to either is refused without converting the file. Earlier readers can reject newer formats.
- The [CLI launcher](../continuum/app/projects/__main__.py) delegates to the application. Python clients should use [open_project](../continuum/app/projects/service.py) and its service in place of the old store module.

## Recovery

Keep SQLite companion files in place. Run `python -m continuum.app.projects show "$db"`. For a workspace with several projects, add `--project UUID` to both inspection and recovery commands.

If the diagnostic calls for recovery, close other connections. With write access to the file and directory, run `python -m continuum.app.projects show "$db" --recover`. SQLite rolls back interrupted work for the entire file before project selection. If you do not know the ID and see a selection error after recovery, run `python -m continuum.app.projects list "$db"` and inspect the saved project by ID. Check the returned records before retrying. A broken reference in any project blocks history reads for the workspace. Journal recovery cannot fix inconsistent records. Use a known good backup for damaged files or a missing journal.

## Maintainers

Follow the [architecture guide](architecture.md). Install with `python -m pip install '.[test]'` and run `python -m pytest --import-mode=importlib --doctest-modules`. Check CLI and HTTP round trips, duplicate IDs, a cold reopen and rollback across versions. A source label identifies what the caller supplied. The service cannot establish authorship or semantic support.
