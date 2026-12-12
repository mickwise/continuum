"""Prepare a review and validate references against its evidence.

Keep trusted instructions separate from task data. The caller authenticates
the attempt, supplies the authorized sources and owns persistent keys.
"""

from pathlib import Path
from typing import Annotated, Literal

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Role = Literal["discover", "compare", "priority", "challenge", "audit"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")]


class Source(BaseModel):
    """Represent one authorized passage.

    Attributes
    ----------
    name : str
        Human-readable alias in this packet.
    passage : str
        Untrusted evidence text supplied as data.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    name: Slug
    passage: Text


class Finding(BaseModel):
    """Represent a review result before scientific adjudication.

    Attributes
    ----------
    reason : str
        Explanation of the result or evidence gap.
    sources : tuple of str
        Cited aliases. An empty tuple can indicate missing evidence.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    reason: Text
    sources: tuple[Slug, ...]


class Packet(BaseModel):
    """Bind one role and one question to a fixed set of sources.

    Attributes
    ----------
    role : Role
        Trusted selection of the review task.
    question : str
        Research question, sent as data.
    sources : tuple of Source
        Ordered passages visible to the worker.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    role: Role
    question: Text
    sources: tuple[Source, ...] = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_names(self) -> "Packet":
        """Reject ambiguous source names.

        Returns
        -------
        Packet
            Unmodified packet with unique aliases.

        Raises
        ------
        ValueError
            If more than one source uses the same name.
        """
        if len({source.name for source in self.sources}) != len(self.sources):
            raise ValueError("Duplicate source name")
        return self

    def instructions(self) -> str:
        """Render the trusted template for the selected role.

        Returns
        -------
        str
            Instructions without the question or evidence.

        Raises
        ------
        jinja2.TemplateError
            If the template is unavailable or invalid.
        """
        env = Environment(
            loader=FileSystemLoader(Path(__file__).parent),
            undefined=StrictUndefined,
            trim_blocks=True,
        )
        return env.get_template("review.jinja").render(role=self.role)

    def resolve(self, finding: Finding) -> tuple[Source, ...]:
        """Look up citations within this attempt's packet.

        Parameters
        ----------
        finding : Finding
            Validated result from the worker assigned to this packet.

        Returns
        -------
        tuple of Source
            Passages in citation order, possibly empty.

        Raises
        ------
        ValueError
            If a cited source is absent or repeated.
        """
        allowed = {source.name: source for source in self.sources}
        names = finding.sources
        if len(set(names)) != len(names) or not set(names) <= allowed.keys():
            raise ValueError("Unknown or repeated citation")
        return tuple(allowed[name] for name in names)
