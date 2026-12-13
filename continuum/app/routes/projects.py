"""
Map project requests to the same operations used by the command line.

FastAPI supplies validated inputs and runs these synchronous operations
in its thread pool. Each service call owns one transaction.
"""

from typing import Annotated

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from continuum.app.projects import ProjectService
from continuum.project.models import Claim, History, Objection, Project

from .transport import json_body, request_schema


router = APIRouter(prefix="/project")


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


def project_service(request: Request) -> ProjectService:
    """
    Retrieve the service bound to this application.

    Parameters
    ----------
    request : Request
        Request inside the host's application lifespan.

    Returns
    -------
    ProjectService
        Shared service with no open operation or borrowed connection.
    """
    return request.state.projects


Service = Annotated[ProjectService, Depends(project_service)]


@router.get("")
def show(service: Service) -> History:
    """
    Read the committed project in a single snapshot.

    Parameters
    ----------
    service : ProjectService
        Host-selected project.

    Returns
    -------
    History
        Saved claims and objections in insertion order.

    Raises
    ------
    ProjectError
        The project cannot be inspected without operator intervention.
    """
    return service.load()


@router.post("", status_code=201, openapi_extra=request_schema(NewProject))
def create(service: Service, record: Annotated[NewProject, Depends(json_body(NewProject))]) -> Project:
    """
    Create a project at the configured location.

    Parameters
    ----------
    service : ProjectService
        Host-selected project.
    record : NewProject
        Validated request.

    Returns
    -------
    Project
        New project with its assigned identity.

    Raises
    ------
    ValueError, OSError, ProjectError
        Invalid name, occupied path or storage failure.
    """
    return service.create(record.name)


@router.post("/claims", status_code=201, openapi_extra=request_schema(Claim))
def add_claim(service: Service, record: Annotated[Claim, Depends(json_body(Claim))]) -> Claim:
    """
    Save a claim with its ordered evidence.

    Parameters
    ----------
    service : ProjectService
        Host-selected project.
    record : Claim
        Validated request.

    Returns
    -------
    Claim
        Committed claim.

    Raises
    ------
    ProjectError
        The operation conflicts with saved history or storage is unavailable.
    """
    return service.add_claim(record)


@router.post("/objections", status_code=201, openapi_extra=request_schema(Objection))
def add_objection(service: Service, record: Annotated[Objection, Depends(json_body(Objection))]) -> Objection:
    """
    Record a challenge to a saved claim.

    Parameters
    ----------
    service : ProjectService
        Host-selected project.
    record : Objection
        Validated request.

    Returns
    -------
    Objection
        Committed objection.

    Raises
    ------
    ProjectError
        The operation conflicts with saved history or storage is unavailable.
    """
    return service.add_objection(record)
