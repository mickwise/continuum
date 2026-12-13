"""
Translate HTTP request bodies and application errors at the transport boundary.

Validate original bytes before a JSON decoder could collapse repeated keys.
The command line uses the same record parser.
"""

from collections.abc import AsyncIterator, Awaitable, Callable

from fastapi import HTTPException, Request
from pydantic import BaseModel, ValidationError

from .errors import (
    InvalidProject, ProjectBusy, ProjectError, ProjectMissing,
    RecordConflict, RecoveryRequired, UnknownClaim,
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
    except ProjectError as error:
        status = {
            ProjectMissing: 404, UnknownClaim: 404, RecordConflict: 409,
            RecoveryRequired: 409, InvalidProject: 409, ProjectBusy: 503,
        }.get(type(error), 500)
        raise HTTPException(status, str(error)) from None
    except FileExistsError:
        raise HTTPException(409, "The project or its companion file already exists.") from None
    except OSError:
        raise HTTPException(500, "Check access to the configured project directory.") from None
    except ValidationError:
        raise HTTPException(422, "Check the submitted project name.") from None
