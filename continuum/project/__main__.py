"""
Create, update or inspect one local research project from the command line.

Run ``python -m continuum.project --help`` for the four commands. A successful
command writes one JSON document to standard output. Invalid arguments,
records and project files produce a diagnostic on standard error and exit
status 2. Diagnostics omit submitted values, paths and exception text.

``show PATH`` opens the project read-only. After an interrupted write,
``show PATH --recover`` allows SQLite to roll back the unfinished transaction.
Both commands return the committed history without appending a record.

Examples
--------
Create and reopen a disposable project without relying on a particular UUID.

>>> import json
>>> from contextlib import redirect_stdout
>>> from io import StringIO
>>> from tempfile import TemporaryDirectory
>>> output = StringIO()
>>> with TemporaryDirectory() as folder, redirect_stdout(output):
...     path = str(Path(folder) / "notes.sqlite3")
...     main(["create", path, "Clock observations"])
...     main(["show", path])
>>> project, history = map(json.loads, output.getvalue().splitlines())
>>> history == {"project": project, "claims": [], "objections": []}
True
"""

import argparse
import json
from collections.abc import Sequence
from pathlib import Path

from pydantic import ValidationError

from continuum.project import store
from continuum.project.models import Claim, History, Objection, Project


def _parser() -> argparse.ArgumentParser:
    """
    Describe the arguments for each project operation.

    Parsing errors propagate to the caller for redaction. Building the
    parser neither inspects process arguments nor opens any files.

    Returns
    -------
    argparse.ArgumentParser
        A new parser with a required command and a project path.
        Only the two append commands accept a JSON input file. Only
        show accepts the optional recovery flag.
    """
    parser = argparse.ArgumentParser(
        prog="python -m continuum.project",
        description="Record claims and objections in a local SQLite project. "
        "Each command prints one JSON document.",
        allow_abbrev=False,
        exit_on_error=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("create", "Create a new project without replacing an existing file."),
        ("claim", "Add a premise, inference, conclusion and supporting passage."),
        ("object", "Challenge the premise, inference or conclusion of a saved claim."),
        ("show", "Show the project, claims and objections."),
    ):
        command = commands.add_parser(
            name,
            help=description,
            description=description,
            allow_abbrev=False,
            exit_on_error=False,
        )
        command.add_argument("path", type=Path, metavar="PATH", help="SQLite project file")
        if name == "create":
            command.add_argument("name", metavar="NAME", help="Nonblank project name")
        elif name == "show":
            command.add_argument(
                "--recover",
                action="store_true",
                help="Allow SQLite to roll back an interrupted write before reading "
                "the history. Requires write access. The default is read-only.",
            )
        elif name in {"claim", "object"}:
            fields = (
                "premise, inference, conclusion and evidence"
                if name == "claim"
                else "claim_id, target, reason and evidence"
            )
            command.add_argument(
                "json_file",
                type=Path,
                metavar="JSON_FILE",
                help=f"One UTF-8 JSON object with {fields}. Each key must be unique.",
            )
            command.epilog = (
                "Evidence requires source, version, locator and text. "
                "Omit id to generate a new UUID."
            )
    return parser


def _check_keys(pairs: list[tuple[str, object]]) -> None:
    """
    Reject repeated names in one JSON object before field validation.

    The JSON decoder calls this hook for each object, including evidence.
    It decodes escapes before handing over the pairs, so alternate spellings
    of the same key compare equal. The hook discards decoded values because
    Pydantic validates the original bytes in JSON mode.

    Parameters
    ----------
    pairs : list of tuple of str and object
        Decoded names and values in the order supplied for one object.

    Returns
    -------
    None
        The decoder needs no replacement object for this check.

    Raises
    ------
    ValueError
        A decoded key occurs more than once, even if both values agree.

    Examples
    --------
    >>> json.loads(r'{"evidence":{"text":"a","t\\u0065xt":"b"}}',
    ...            object_pairs_hook=_check_keys)
    Traceback (most recent call last):
        ...
    ValueError: Duplicate JSON key
    """
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("Duplicate JSON key")


def _validation_message(error: ValidationError) -> str:
    """
    Describe the first invalid field without quoting untrusted input.

    Parameters
    ----------
    error : pydantic.ValidationError
        Failure from a project model. Unexpected keys and validator
        messages can contain submitted text and must remain private.

    Returns
    -------
    str
        A corrective hint based on the error kind and declared fields.
    """
    issue = error.errors(include_input=False, include_context=False, include_url=False)[0]
    if issue["type"] == "json_invalid":
        return "Expected a valid UTF-8 JSON document."
    if issue["type"] == "extra_forbidden":
        return "Remove unexpected fields from the JSON object."
    if not issue["loc"]:
        return "Expected one valid project record."
    field = ".".join(map(str, issue["loc"]))
    if issue["type"] == "missing":
        return f"Missing required field {field}."
    if field == "target":
        return "Choose premise, inference or conclusion as the objection target."
    if field in {"id", "claim_id"}:
        return f"Supply a valid UUID for {field}."
    if field == "evidence":
        return "Evidence must contain source, version, locator and text."
    return f"Supply nonblank text for {field}."


def main(argv: Sequence[str] | None = None) -> None:
    """
    Run one command and print its result after the store operation succeeds.

    The caller owns the project and input files. The CLI reads and closes
    each input file once. It checks key uniqueness and validates the same
    bytes before appending a record. The store owns database connections
    and transactions. Explicit recovery can change the file before project
    validation. An output failure after a write leaves the committed change
    in place.

    Parameters
    ----------
    argv : sequence of str or None, optional
        Command and arguments without the program name. The default,
        None, reads them from the current process. Pass ``--recover``
        with ``show`` to permit rollback on the existing project.

    Returns
    -------
    None
        Writes one project, claim, objection or history as JSON followed
        by a newline on standard output.

    Raises
    ------
    SystemExit
        With status 0 for help or 2 for invalid arguments, unreadable
        input, rejected records or project errors.
    OSError
        If the output stream cannot accept the response.
    """
    parser = _parser()
    try:
        args = parser.parse_args(argv)
    except argparse.ArgumentError:
        parser.error("Invalid arguments. Use --help to see the available commands.")

    result: Project | Claim | Objection | History
    try:
        if args.command == "create":
            result = store.create(args.path, args.name)
        elif args.command == "show":
            result = store.load(args.path, recover=args.recover)
        else:
            payload = args.json_file.read_bytes()
            try:
                json.loads(payload, object_pairs_hook=_check_keys)
            except (ValueError, RecursionError):
                parser.error("Expected valid UTF-8 JSON with no duplicate keys.")
            if args.command == "claim":
                result = Claim.model_validate_json(payload)
                store.add_claim(args.path, result)
            else:
                result = Objection.model_validate_json(payload)
                store.add_objection(args.path, result)
    except ValidationError as error:
        parser.error(_validation_message(error))
    except FileExistsError:
        parser.error("The project file already exists. Choose a new path.")
    except OSError:
        parser.error("Cannot access a file. Check the paths and permissions.")
    except store.RecoveryRequired:
        parser.error(
            "SQLite needs to roll back an interrupted write. Keep the project and its "
            "journal together. Run 'python -m continuum.project show PATH --recover' "
            "with write access."
        )
    except ValueError:
        hints = {
            "create": "Check the project name and destination directory.",
            "claim": "Check that the project is writable and the claim ID is unused.",
            "object": "Check that the project contains the claim and the objection ID is unused.",
            "show": "Check that the project file exists and uses a supported format.",
        }
        parser.error(hints[args.command])

    print(result.model_dump_json(ensure_ascii=True))


if __name__ == "__main__":
    main()
