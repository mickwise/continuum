# Keep a claim and its objections in a local project

A claim records a premise, the inference you made and a conclusion. Save the exact passage that led to the claim. When new evidence arrives, add an objection to one part of the argument. The original evidence stays available even if the conclusion turns out to be wrong.

## Try it in four commands

Follow the [installation and project creation steps](../../README.md#what-works-today) first. Continue in the same shell with a fresh `project_dir`. This example uses invented data and a disposable directory. Choose a private directory outside the repository for your own work.

**1. Record an initial interpretation.** The log reports that a run began. An analyst infers completion from the scheduled duration.

```sh
db="$project_dir/notes.sqlite3"
cat > "$project_dir/claim.json" <<'JSON'
{
  "premise": "The trial started at noon.",
  "inference": "The scheduled interval elapsed without interruption.",
  "conclusion": "The trial ran for an hour.",
  "evidence": {
    "source": "Trial log",
    "version": "1",
    "locator": "Line 1",
    "text": "12:00 Start"
  }
}
JSON
python -m continuum.project claim "$db" "$project_dir/claim.json" > "$project_dir/saved.json"
```

**2. Inspect the saved claim.** The command opens the file again. Expect a claim with an assigned ID and no objections. This means the inference has yet to be challenged here.

```sh
python -m continuum.project show "$db"
```

**3. Attach later evidence.** The completed log shows a stop after ten minutes. The start time still stands. Use the returned claim ID to challenge the inference specifically.

```sh
python - "$project_dir" <<'PY'
import json
import sys
from pathlib import Path

folder = Path(sys.argv[1])
claim = json.loads((folder / "saved.json").read_text(encoding="utf-8"))
objection = {
    "claim_id": claim["id"],
    "target": "inference",
    "reason": "The run stopped before the scheduled end.",
    "evidence": {
        "source": "Trial log",
        "version": "2",
        "locator": "Line 2",
        "text": "12:10 Stop",
    },
}
(folder / "objection.json").write_text(json.dumps(objection), encoding="utf-8")
PY
python -m continuum.project object "$db" "$project_dir/objection.json"
```

**4. Reopen the record.** The project now contains the original claim with version 1 of the log and an objection with version 2. The software preserves both statements. A reader still has to assess the evidence.

```sh
python -m continuum.project show "$db"
```

## Command and storage contract

| Command after `python -m continuum.project` | Result on standard output |
|---|---|
| `create PATH NAME` | New project with its ID and name. Choose a new file in an existing directory. |
| `claim PATH JSON_FILE` | Saved claim with its ID and one passage. |
| `object PATH JSON_FILE` | Saved objection with its ID and the ID of an existing claim in this file. Choose `premise`, `inference` or `conclusion`. |
| `show PATH` | Read-only snapshot of the project and both collections in insertion order within each collection. |
| `show PATH --recover` | Let SQLite recover the existing file with write access and return the same kind of snapshot. No records are appended. |

Pass one UTF-8 JSON object per input file. Supply every field shown in the example. Repeated keys, extra fields and blank text are invalid. Omit the record's own `id` to generate a UUID, or supply a fresh UUID. IDs must be unique within the file. An objection needs a claim ID even when the two passages are identical. A source name from a [review packet](../../plugins/review/README.md) has meaning only in that packet. Use a stable source reference, version and specific location here.

A successful command prints one JSON document. An input or storage error exits with code 2 and a diagnostic on standard error. Check the path, access, project format, input fields and IDs.

Treat the database, input files and printed passages as private. Store only permitted excerpts. Use a local disk with SQLite locking and hard links. Keep a separate backup with the database closed. Leave SQLite's companion files alone. These commands do not verify the source, decide a dispute, import a desktop workspace or contact a model.

## Recover an interrupted write

If a write was interrupted or you lost its response, run `python -m continuum.project show "$db"` before retrying. Keep the database and its SQLite companion files together at their original paths. If the message recommends `--recover`, close other connections to this project and run the following command with write access to the file and its directory.

```sh
python -m continuum.project show "$db" --recover
```

SQLite can roll back an unfinished transaction before the store validates the project. Use this option only on the intended project. It cannot repair a damaged file or restore a missing journal. Check the returned history for the record before deciding whether to retry. Repeating input without a fixed ID can create a second observation.

## Maintain the component

[Models](models.py) own field validation and snapshot invariants. The [store](store.py) owns the SQLite format, identity checks, ordered reads and transactional writes. The [CLI](__main__.py) handles arguments, local files and JSON responses. Keep database access in the store. Check existing files before changing the format and test upgrade and rollback behavior before supporting a new version.

Run these checks in a fresh Python 3.13 environment from the repository root.

```sh
python -m pip install '.[test]'
python -m pytest --import-mode=importlib --doctest-modules
```

The [store tests](../../tests/test_project_store.py) exercise persistence and rejected writes. The [command tests](../../tests/test_project_cli.py) use separate processes to catch errors a single in-memory session would hide.
