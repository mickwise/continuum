"""
Identify actionable failures shared by project clients.

Messages omit raw SQL, submitted values and paths. Only the application
boundary translates these failures to exit codes or HTTP responses.
"""


class ProjectError(ValueError):
    """
    Signal a failed project operation with a client-safe diagnostic.

    Attributes
    ----------
    detail : str
        Default recovery guidance for this category of failure.
    """

    detail = "Could not complete the project operation."

    def __str__(self) -> str:
        """
        Return only trusted class-level guidance.

        Returns
        -------
        str
            The diagnostic without driver exception arguments.
        """
        return self.detail


class RecordConflict(ProjectError):
    """
    Identify an ID already in use in the selected project.

    Attributes
    ----------
    detail : str
        Guidance for identifying a previously committed operation.
    """

    detail = "This record ID is in use. Inspect the saved record before retrying."


class UnknownClaim(ProjectError):
    """
    Indicate a reference outside the current project's claim set.

    Attributes
    ----------
    detail : str
        Guidance for choosing valid links.
    """

    detail = "Choose a target and any counterclaim from the saved claims in this project."


class UnknownProject(ProjectError):
    """
    Refuse a project identifier absent from the configured workspace.

    Attributes
    ----------
    detail : str
        Instructions for choosing a saved project.
    """

    detail = "Choose an ID from the projects in this workspace."


class SelectionRequired(ProjectError):
    """
    Prevent implicit selection when several projects share a file.

    Attributes
    ----------
    detail : str
        Guidance for supplying the missing identifier.
    """

    detail = "Several projects share this file. Select a project by UUID."


class LegacyProject(ProjectError):
    """
    Preserve the single project limit of older formats.

    Attributes
    ----------
    detail : str
        Guidance for creating a separate workspace.
    """

    detail = "This file holds one legacy project. Create a fresh workspace for multiple projects."
