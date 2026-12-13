"""
Run the project commands with ``python -m continuum.project``.

The application CLI owns argument parsing, project access and diagnostics.
Importing this launcher runs no command and opens no project.
"""

from continuum.app.projects.cli import main


if __name__ == "__main__":
    main()
