"""
Create, update or inspect local research projects from the command line.

Run ``python -m continuum.app.projects --help`` for the commands. A successful
command writes one JSON document to standard output. Invalid arguments,
records and project files produce a diagnostic on standard error and exit
status 2. Diagnostics omit submitted values and paths. Only application
errors with safe messages are shown directly.

``show PATH`` opens the project read-only. After an interrupted write,
``show PATH --recover`` allows SQLite to roll back the unfinished transaction.
Both commands return the committed history without appending a record.

Examples
--------
Inspect a command without opening a file.

>>> command = _parser().parse_args(["show", "notes.sqlite3", "--recover"])
>>> command.path == Path('notes.sqlite3') and command.recover
True
"""

import argparse
import json
from pathlib import Path
from uuid import UUID

from pydantic import ValidationError

from continuum.libs.projects.models import Claim, History, Objection, Project

from ..db.errors import DatabaseError, RecoveryRequired
from .errors import ProjectError
from .payloads import parse_record
from .service import open_project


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
        prog="python -m continuum.app.projects",
        description="Record claims and objections in a local SQLite workspace. "
        "Each command prints one JSON document.",
        allow_abbrev=False,
        exit_on_error=False,
    )
    commands = parser.add_subparsers(dest="command", required=True)
    for name, description in (
        ("create", "Create a new project without replacing an existing file."),
        ("add-project", "Add a project to an existing workspace."),
        ("list", "List saved project IDs and names in creation order."),
        ("claim", "Add a claim with one or more supporting passages."),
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
        command.add_argument("path", type=Path, metavar="PATH", help="SQLite workspace file")
        if name == "list":
            continue
        if name in ("create", "add-project"):
            command.add_argument("name", metavar="NAME", help="Nonblank project name")
            continue
        command.add_argument(
            "--project", type=UUID, action="append", metavar="UUID",
            help="Select by project ID. Required when more than one project is saved.",
        )
        if name == "show":
            command.add_argument(
                "--recover",
                action="store_true",
                help="Allow SQLite to roll back an interrupted write before reading "
                "the history. Requires write access. The default is read-only.",
            )
        else:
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
                "Supply evidence as a nonempty array of passages with source, version, "
                "locator and text. A single passage object is also accepted. "
                "Omit id to generate a UUID."
            )
            if name == "object":
                command.epilog += (
                    " To cite a competing argument, set counterclaim_id to the UUID "
                    "of a different claim in this project."
                )
    return parser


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
        A corrective hint using only known field names and error kinds.

    Examples
    --------
    >>> try:
    ...     Objection.model_validate_json('{"claim_id":"unknown"}')
    ... except ValidationError as error:
    ...     _validation_message(error)
    'Supply a valid UUID for claim_id.'
    """
    issue = error.errors(include_input=False, include_context=False, include_url=False)[0]
    if issue["type"] == "json_invalid":
        return "Expected a valid UTF-8 JSON document."
    if issue["type"] == "extra_forbidden":
        return "Remove unexpected fields from the JSON object."
    if not issue["loc"]:
        if issue["type"] == "value_error":
            return "Use different saved claims for claim_id and counterclaim_id."
        return "Expected one JSON object for this record."
    field = issue["loc"][0]
    if field == "evidence":
        return "Supply one or more passages with nonblank source, version, locator and text."
    if field == "target":
        return "Choose premise, inference or conclusion as the objection target."
    if field in {"id", "claim_id", "counterclaim_id"}:
        return f"Supply a valid UUID for {field}."
    if field in {"name", "premise", "inference", "conclusion", "reason"}:
        return f"Supply nonblank text for {field}."
    return "Check the fields for this record."


def main() -> None:
    """
    Run one command and print its result after the service succeeds.

    The caller owns the project and input files. The CLI reads and closes
    each input file once and passes its bytes to the shared record parser.
    The application owns the service and its transactions. Explicit recovery
    can change the file before project validation. A failed output operation
    leaves any committed change in place.

    Returns
    -------
    None
        Writes a project, project list, claim, objection or history as JSON followed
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
    result: Project | tuple[Project, ...] | Claim | Objection | History
    try:
        args = parser.parse_args()
        selection = getattr(args, "project", None) or []
        if len(selection) > 1:
            parser.error("Supply only one project ID.")
        project_id = selection[0] if selection else None
        with open_project(args.path) as service:
            if args.command == "create":
                result = service.create(args.name)
            elif args.command == "add-project":
                result = service.add_project(args.name)
            elif args.command == "list":
                result = service.list_projects()
            elif args.command == "show":
                result = service.load(project_id=project_id, recover=args.recover)
            else:
                raw = args.json_file.read_bytes()
                if args.command == "claim":
                    result = service.add_claim(parse_record(raw, Claim), project_id=project_id)
                else:
                    result = service.add_objection(parse_record(raw, Objection), project_id=project_id)
    except argparse.ArgumentError:
        parser.error("Invalid arguments. Use --help to see the available commands.")
    except RecoveryRequired:
        parser.error(
            "SQLite needs to roll back an interrupted write. Keep the project and its "
            "journal together. Run 'python -m continuum.app.projects show PATH --recover' "
            "with write access. Add --project UUID for a shared workspace."
        )
    except (DatabaseError, ProjectError) as error:
        parser.error(str(error))
    except ValidationError as error:
        parser.error(_validation_message(error))
    except ValueError:
        parser.error("Expected valid UTF-8 JSON with no duplicate keys.")
    except FileExistsError:
        parser.error("A project or companion file already exists. Choose a new path.")
    except OSError:
        parser.error("Cannot access a file. Check the paths and permissions.")

    if isinstance(result, tuple):
        print(json.dumps([project.model_dump(mode="json") for project in result]))
    else:
        print(result.model_dump_json(ensure_ascii=True))
