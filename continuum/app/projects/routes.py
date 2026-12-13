"""
Map project requests to the same operations used by the command line.

FastAPI supplies validated inputs and runs these synchronous operations
in its thread pool. Each service call owns one transaction.
"""

from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict

from continuum.libs.projects.models import Claim, History, Objection, Project

from .service import ProjectService
from .transport import json_body, project_selection, project_service


router = APIRouter()


class NewProject(BaseModel):
    """
    Identify a project by name while reserving ID assignment for the service.

    Parameters
    ----------
    name : str
        Name submitted by the local client.

    Attributes
    ----------
    name : str
        Proposed display name. The service validates it before publication.
    """

    model_config = ConfigDict(strict=True, extra="forbid")
    name: str


Service = Annotated[ProjectService, Depends(project_service, scope="function")]
Selection = Annotated[UUID | None, Depends(project_selection)]
ProjectName = Annotated[NewProject, Depends(json_body(NewProject))]


@router.get("/projects")
def list_projects(service: Service) -> tuple[Project, ...]:
    """
    List the available identities and display names.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.

    Returns
    -------
    tuple of Project
        Headers in creation order.

    Raises
    ------
    ValueError
        The workspace is missing, invalid or unavailable.
    """
    return service.list_projects()


@router.post("/projects", status_code=201)
def add_project(service: Service, record: ProjectName) -> Project:
    """
    Add a project to an existing workspace.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.
    record : NewProject
        Requested name.

    Returns
    -------
    Project
        Newly committed header.

    Raises
    ------
    ValueError
        Invalid name or incompatible workspace.
    """
    return service.add_project(record.name)


@router.get("/project")
def show(service: Service, project_id: Selection) -> History:
    """
    Read the committed project in a single snapshot.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.
    project_id : uuid.UUID or None
        Select one project or require a single saved header.

    Returns
    -------
    History
        Saved claims and objections in insertion order.

    Raises
    ------
    ValueError
        The project cannot be inspected without operator intervention.
    """
    return service.load(project_id=project_id)


@router.post("/project", status_code=201)
def create(service: Service, record: ProjectName) -> Project:
    """
    Create a project at the configured location.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.
    record : NewProject
        Validated request.

    Returns
    -------
    Project
        New project with its assigned identity.

    Raises
    ------
    ValueError, OSError
        Invalid name, occupied path or storage failure.
    """
    return service.create(record.name)


@router.post("/project/claims", status_code=201)
def add_claim(
    service: Service, record: Annotated[Claim, Depends(json_body(Claim))], project_id: Selection
) -> Claim:
    """
    Save a claim with its ordered evidence.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.
    record : Claim
        Validated request.
    project_id : uuid.UUID or None
        Select one project or require a single saved header.

    Returns
    -------
    Claim
        Committed claim.

    Raises
    ------
    ValueError
        The operation conflicts with saved history or storage is unavailable.
    """
    return service.add_claim(record, project_id=project_id)


@router.post("/project/objections", status_code=201)
def add_objection(
    service: Service, record: Annotated[Objection, Depends(json_body(Objection))], project_id: Selection
) -> Objection:
    """
    Record a challenge to a saved claim.

    Parameters
    ----------
    service : ProjectService
        Host-configured workspace service.
    record : Objection
        Validated request.
    project_id : uuid.UUID or None
        Select one project or require a single saved header.

    Returns
    -------
    Objection
        Committed objection.

    Raises
    ------
    ValueError
        The operation conflicts with saved history or storage is unavailable.
    """
    return service.add_objection(record, project_id=project_id)
