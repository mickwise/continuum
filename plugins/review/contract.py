"""
Prepare review instructions and resolve citations within one packet.

Only the review role selects the instructions. The question and source
passages travel separately as task data.

Notes
-----
The caller authenticates the attempt and supplies its authorized sources.
`Packet.resolve` checks citation names and returns the matching passages.
The reviewer must judge whether those passages support the finding.

Examples
--------
A source can belong to the packet and still leave the question open.

>>> log = Source(name="log", passage="The test started at noon.")
>>> packet = Packet(role="audit", question="Did it pass?", sources=(log,))
>>> gap = Finding(reason="No outcome was recorded.", sources=("log",))
>>> packet.resolve(gap)[0].passage
'The test started at noon.'
"""

from pathlib import Path
from typing import Annotated, Literal

from jinja2 import Environment, FileSystemLoader, StrictUndefined
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field, StringConstraints, model_validator

Role = Literal["discover", "compare", "priority", "challenge", "audit"]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Slug = Annotated[str, StringConstraints(pattern=r"^[a-z][a-z0-9]*(?:-[a-z0-9]+)*$")]


def freeze_array(value: object) -> object:
    """
    Convert a decoded JSON array to an immutable sequence.

    Parameters
    ----------
    value : object
        A field as supplied by the caller or tool adapter.

    Returns
    -------
    object
        A tuple for lists. All other inputs pass through unchanged so
        strict field and element validators can reject invalid data.
    """
    return tuple(value) if isinstance(value, list) else value


class Source(BaseModel):
    """
    Represent one authorized passage.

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
    """
    Represent a review result before scientific adjudication.

    Attributes
    ----------
    reason : str
        Explanation of the result or evidence gap.
    sources : tuple of str
        Cited aliases. An empty tuple can indicate missing evidence.
    """

    model_config = ConfigDict(extra="forbid", frozen=True, strict=True)
    reason: Text
    sources: Annotated[tuple[Slug, ...], BeforeValidator(freeze_array)]


class Packet(BaseModel):
    """
    Bind one role and one question to a fixed set of sources.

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
    sources: Annotated[tuple[Source, ...], BeforeValidator(freeze_array)] = Field(min_length=1)

    @model_validator(mode="after")
    def distinct_names(self) -> "Packet":
        """
        Reject ambiguous source names.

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
        """
        Render the trusted template for the selected role.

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
        """
        Look up citations within this attempt's packet.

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
