"""
Translate HTTP request bodies and application errors at the transport boundary.

Validate original bytes before a JSON decoder could collapse repeated keys.
The command line uses the same record parser.
"""

from collections.abc import Awaitable, Callable

from fastapi import HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ..errors import (
    InvalidProject, ProjectBusy, ProjectError, ProjectMissing,
    RecordConflict, RecoveryRequired, UnknownClaim,
)
from ..payloads import parse_record


def request_schema(model: type[BaseModel]) -> dict:
    """
    Describe the input that the original-byte parser validates.

    Parameters
    ----------
    model : type of BaseModel
        Request contract. Nested passages are shared with response schemas.

    Returns
    -------
    dict
        Required JSON request body for the generated API description.
    """
    schema = model.model_json_schema(ref_template="#/components/schemas/{model}")
    schema.pop("$defs", None)
    return {"requestBody": {"required": True, "content": {"application/json": {"schema": schema}}}}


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


async def project_error(request: Request, error: Exception) -> JSONResponse:
    """
    Translate project failures without echoing user data or driver messages.

    Parameters
    ----------
    request : Request
        Failed request. No body or path is logged.
    error : Exception
        Application, validation or file error.

    Returns
    -------
    JSONResponse
        A single corrective detail with a stable status for each category.
    """
    if isinstance(error, ProjectError):
        status = {
            ProjectMissing: 404, UnknownClaim: 404, RecordConflict: 409,
            RecoveryRequired: 409, InvalidProject: 409, ProjectBusy: 503,
        }.get(type(error), 500)
        detail = str(error)
    elif isinstance(error, FileExistsError):
        status, detail = 409, "The project or its companion file already exists."
    elif isinstance(error, OSError):
        status, detail = 500, "Check access to the configured project directory."
    else:
        status, detail = 422, "Check the submitted project name."
    return JSONResponse({"detail": detail}, status_code=status)
