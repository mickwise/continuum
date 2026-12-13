"""
Expose one host-selected project to a trusted frontend.

The host supplies the database path at startup. Requests cannot select a
file or authorize journal recovery. The host owns authentication and network
exposure. The app starts no listener and permits no cross-origin requests
by default. The CLI and HTTP handlers share a parser and application service.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict
from starlette.concurrency import run_in_threadpool

from continuum.project.models import Claim, History, Objection, Project

from .bootstrap import open_project
from .errors import (
    InvalidProject, ProjectBusy, ProjectError, ProjectUnavailable,
    RecordConflict, RecoveryRequired, UnknownClaim,
)
from .payloads import parse_record
from .projects import ProjectService


class NewProject(BaseModel):
    """
    Identify a project by name while reserving ID assignment for the service.

    Attributes
    ----------
    name : str
        Proposed display name. The service validates it before publication.
    """

    model_config = ConfigDict(strict=True, extra="forbid")
    name: str


def _body(model: type[BaseModel]) -> dict:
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


async def _parse[T: BaseModel](request: Request, model: type[T]) -> T:
    """
    Validate the raw request before duplicate JSON keys can disappear.

    Parameters
    ----------
    request : Request
        Incoming request with a JSON media type.
    model : type of BaseModel
        Operation-specific input contract.

    Returns
    -------
    T
        Validated record with no open database transaction.

    Raises
    ------
    HTTPException
        Status 415 for unsupported media or 422 for ambiguous or invalid data.
    """
    if request.headers.get("content-type", "").partition(";")[0].strip().lower() != "application/json":
        raise HTTPException(415, "Send this record as application/json.")
    try:
        return parse_record(await request.body(), model)
    except ValueError:
        raise HTTPException(422, "Check required fields, unique keys and valid record links.") from None


async def _error(request: Request, error: Exception) -> JSONResponse:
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
            ProjectUnavailable: 404, UnknownClaim: 404, RecordConflict: 409,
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


def create_app(path: Path) -> FastAPI:
    """
    Construct a local ASGI application for one trusted project location.

    Parameters
    ----------
    path : pathlib.Path
        Existing or prospective SQLite project file chosen by the host.

    Returns
    -------
    FastAPI
        Application requiring lifespan startup and shutdown. Blocking
        storage calls run on worker threads with independent transactions.
    """
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[dict[str, ProjectService]]:
        """
        Own connection factories for one server lifetime.

        Parameters
        ----------
        app : FastAPI
            Application started by the host.

        Yields
        ------
        dict of str to ProjectService
            Request state backed by engines disposed at shutdown.

        Raises
        ------
        ValueError, OSError
            The configured path cannot be used.
        """
        with open_project(path) as service:
            yield {"projects": service}

    app = FastAPI(title="Continuum", lifespan=lifespan, docs_url=None, redoc_url=None)
    for error in (ProjectError, FileExistsError, OSError, ValueError):
        app.add_exception_handler(error, _error)

    @app.get("/project")
    def show(request: Request) -> History:
        """
        Read the complete saved history in one read-only snapshot.

        Parameters
        ----------
        request : Request
            Host-bound project context.

        Returns
        -------
        History
            Saved claims and objections in insertion order.

        Raises
        ------
        ProjectError
            The snapshot is unavailable or requires explicit local recovery.
        """
        return request.state.projects.load()

    @app.post("/project", status_code=201, openapi_extra=_body(NewProject))
    async def create(request: Request) -> Project:
        """
        Publish a new project at the configured location.

        Parameters
        ----------
        request : Request
            JSON object with a nonblank name.

        Returns
        -------
        Project
            New project with its assigned identity.

        Raises
        ------
        HTTPException, ValueError, OSError
            Invalid input, occupied location or storage failure.
        """
        entry = await _parse(request, NewProject)
        return await run_in_threadpool(request.state.projects.create, entry.name)

    @app.post("/project/claims", status_code=201, openapi_extra=_body(Claim))
    async def add_claim(request: Request) -> Claim:
        """
        Record one argument and its ordered passages.

        Parameters
        ----------
        request : Request
            JSON claim in the current project context.

        Returns
        -------
        Claim
            Committed claim.

        Raises
        ------
        HTTPException, ProjectError
            Invalid input, conflicting identity or unavailable project.
        """
        record = await _parse(request, Claim)
        return await run_in_threadpool(request.state.projects.add_claim, record)

    @app.post("/project/objections", status_code=201, openapi_extra=_body(Objection))
    async def add_objection(request: Request) -> Objection:
        """
        Link a challenge to its target and optional counterclaim.

        Parameters
        ----------
        request : Request
            JSON objection in the current project context.

        Returns
        -------
        Objection
            Committed challenge with its saved evidence.

        Raises
        ------
        HTTPException, ProjectError
            Invalid input, missing link, conflicting ID or unavailable project.
        """
        record = await _parse(request, Objection)
        return await run_in_threadpool(request.state.projects.add_objection, record)

    return app
