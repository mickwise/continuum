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
```

Expect one claim, two original passages and a separate objection with the later passage. Success prints one JSON document. Input or storage failures exit 2 with a diagnostic on standard error. Keep input and output private.

## HTTP

The trusted local host chooses one project path and generates a fresh token per application instance. Pass an absolute `pathlib.Path` as `path` to the [application factory](../continuum/app/bootstrap.py).

```python
from secrets import token_urlsafe

from continuum.app.bootstrap import create_app

token = token_urlsafe(32)
app = create_app(path, token=token)
```

Run the app on loopback with ASGI lifespan enabled. Give only the intended local client the token over a private channel. Send it on every request as `Authorization: Bearer <token>`. Never log the token or put it in a URL. Missing or incorrect credentials return 401. Restart with a fresh token to revoke access. This grants the client all four operations on one file. There are no individual accounts or roles. The CLI relies on local file permissions.

The host uses this guide for the four request formats. The local app exposes no OpenAPI or interactive documentation endpoint. Startup sets up access to the chosen path. Only an explicit creation request creates a project. Clients cannot select the file.

| Request | Body | Result |
|---|---|---|
| `POST /project` | `{"name":"Trial timing"}` | 201 and the new project |
| `POST /project/claims` | Claim JSON above | 201 and the stored claim |
| `POST /project/objections` | Objection JSON above | 201 and the stored objection |
| `GET /project` | None | 200 and the read-only history |

Send UTF-8 JSON with `Content-Type: application/json`. Check the response detail on failure. Check missing files or claim IDs on 404, conflicts and recovery on 409, content type on 415, fields on 422, access or storage failures on 500 and lock contention on 503. Read the project before retrying a write whose outcome is unknown.

## Compatibility

Import the [record types](../continuum/libs/projects/models.py) from `continuum.libs.projects.models`. The project commands run under `python -m continuum.app.projects`. These package names replace the earlier development paths. Existing database files and JSON exports keep their formats.

- Each record has a UUID unique within the file. Supply one to recognize your write across retries, or omit it to generate one. Use an existing claim ID for `claim_id`. An optional `counterclaim_id` links another claim in the same file. Its default is null. Choose `premise`, `inference` or `conclusion` for the target.
- The service accepts one legacy passage object or a nonempty array. Output always uses ordered arrays. Text keeps its whitespace. Blank fields, repeated keys and unknown fields fail validation. Clients expecting a single object must update their readers.
- A version 1 file stays unchanged on read. Its first successful append upgrades the schema in the write transaction. Back up the closed file before upgrading. Earlier readers can reject version 2 files.
- The [CLI launcher](../continuum/app/projects/__main__.py) delegates to the application. Python clients should use [open_project](../continuum/app/projects/service.py) and its service in place of the old store module.

## Recovery

Keep SQLite companion files in place. Run `python -m continuum.app.projects show "$db"`. If the diagnostic calls for recovery, close other connections. With write access to the file and directory, run `python -m continuum.app.projects show "$db" --recover`. This allows SQLite to roll back an interrupted transaction. Check the returned records before retrying. Use a known good backup for damaged files or a missing journal.

## Maintainers

Follow the [architecture guide](architecture.md). Install with `python -m pip install '.[test]'` and run `python -m pytest --import-mode=importlib --doctest-modules`. Check CLI and HTTP round trips, duplicate IDs, a cold reopen and rollback across versions. A source label identifies what the caller supplied. The service cannot establish authorship or semantic support.
