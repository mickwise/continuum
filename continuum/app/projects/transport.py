"""
Translate HTTP request bodies and application errors at the transport boundary.

Validate original bytes before a JSON decoder could collapse repeated keys.
The command line uses the same record parser.
"""

from collections.abc import AsyncIterator, Awaitable, Callable
from uuid import UUID

from fastapi import HTTPException, Request
from pydantic import BaseModel, ValidationError

from ..db.errors import (
    DatabaseBusy, DatabaseError, DatabaseMissing, InvalidDatabase, RecoveryRequired,
)
from .errors import (
    LegacyProject, ProjectError, RecordConflict, SelectionRequired, UnknownClaim, UnknownProject,
)
from .payloads import parse_record
from .service import ProjectService


def json_body[T: BaseModel](model: type[T]) -> Callable[[Request], Awaitable[T]]:
    """
    Bind an operation's record type to a request dependency.

    Parameters
    ----------
    model : type of BaseModel
        Typed input validated by the shared parser.

    Returns
    -------
    callable
        Asynchronous dependency that reads the request before a transaction.
    """

    async def parse(request: Request) -> T:
        """
        Validate the original JSON request.

        Parameters
        ----------
        request : Request
            Request with a JSON media type.

        Returns
        -------
        T
            Validated application input.

        Raises
        ------
        HTTPException
            Status 415 for unsupported media or 422 for invalid data.
        """
        media_type = request.headers.get("content-type", "").partition(";")[0]
        if media_type.strip().lower() != "application/json":
            raise HTTPException(415, "Send this record as application/json.")
        try:
            return parse_record(await request.body(), model)
        except ValueError:
            raise HTTPException(422, "Check required fields, unique keys and valid record links.") from None

    return parse


def project_selection(request: Request) -> UUID | None:
    """
    Decode one optional project selector without echoing submitted values.

    Parameters
    ----------
    request : Request
        History or append request with at most one project_id parameter.

    Returns
    -------
    uuid.UUID or None
        Requested identity or None for automatic single-project selection.

    Raises
    ------
    HTTPException
        The selector is malformed, misspelled or repeated.
    """
    if not request.query_params:
        return None
    values = request.query_params.getlist("project_id")
    if len(values) == 1 and len(request.query_params) == 1:
        try:
            return UUID(values[0])
        except ValueError:
            pass
    raise HTTPException(422, "Supply one project_id UUID.")


async def project_service(request: Request) -> AsyncIterator[ProjectService]:
    """
    Supply the host's service and translate failures only on project routes.

    Parameters
    ----------
    request : Request
        Request in the active application lifespan.

    Yields
    ------
    ProjectService
        Shared service. Each operation releases its connection before returning.

    Raises
    ------
    HTTPException
        A project operation failed. Only the public guidance crosses HTTP.
    """
    try:
        yield request.state.projects
    except (DatabaseError, ProjectError) as error:
        status = {
            DatabaseMissing: 404, UnknownProject: 404, UnknownClaim: 404,
            RecordConflict: 409, SelectionRequired: 409, LegacyProject: 409,
            RecoveryRequired: 409, InvalidDatabase: 409, DatabaseBusy: 503,
        }.get(type(error), 500)
        raise HTTPException(status, str(error)) from None
    except FileExistsError:
        raise HTTPException(409, "The project or its companion file already exists.") from None
    except OSError:
        raise HTTPException(500, "Check access to the configured project directory.") from None
    except ValidationError:
        raise HTTPException(422, "Check the submitted project name.") from None
