"""
Build the HTTP application and own its resources from startup to shutdown.

The caller supplies the local path and client token before serving requests.
Importing this module starts no server and opens no database.
"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Depends, FastAPI

from .auth import require_access
from .db import database
from .projects import ProjectService
from .projects.routes import router as project_routes


def create_app(path: Path, *, token: str) -> FastAPI:
    """
    Construct a local ASGI application for one trusted workspace.

    Parameters
    ----------
    path : pathlib.Path
        Existing or prospective SQLite workspace chosen by the host.
    token : str
        Host-generated bearer token shared privately with the local client.

    Returns
    -------
    FastAPI
        Application requiring lifespan startup and shutdown. Blocking
        storage calls run on worker threads with independent transactions.

    Raises
    ------
    ValueError
        The host supplied an invalid token. No project has been opened.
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
        with database(path) as workspace:
            yield {"projects": ProjectService(workspace)}

    app = FastAPI(
        title="Continuum",
        lifespan=lifespan,
        dependencies=[Depends(require_access(token))],
        openapi_url=None,
    )
    app.include_router(project_routes)
    return app
