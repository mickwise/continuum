"""
Validate immutable project records and their submitted evidence.

Python callers supply UUID objects and tuples. Nested records can be
model instances or dictionaries. Use `model_validate_json` for UUID strings
and arrays on the wire. Validation preserves nonblank text exactly, rejects
unknown fields and rechecks nested records. It performs no I/O and leaves
caller inputs unchanged on failure.

Notes
-----
History checks project-wide identity uniqueness and claim membership.
The store owns insertion order and enforces these constraints on writes.
Use unique keys in JSON. Pydantic keeps the last value for a repeated key
before field validation, so a model cannot recover the overwritten value.
A passage records what a contributor supplied. Its presence establishes
neither source authenticity nor support for a claim or objection.

Examples
--------
An objection can challenge the inference while preserving the same passage.

>>> log = Passage(source="Clock log", version="1", locator="line 1",
...               text="  Started at noon.\\n")
>>> claim = Claim(premise="The clock started.", inference="It ran for an hour.",
...               conclusion="It stopped at one.", evidence=log)
>>> objection = Objection(claim_id=claim.id, target="inference",
...                       reason="The log gives no duration.", evidence=log)
>>> history = History(project=Project(name="Clocks"), claims=(claim,),
...                   objections=(objection,))
>>> restored = History.model_validate_json(history.model_dump_json())
>>> restored == history
True
>>> restored.objections[0].evidence.text
'  Started at noon.\\n'
"""

from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator


def _nonblank(value: str) -> str:
    """
    Require content without changing the submitted spelling or spacing.

    Parameters
    ----------
    value : str
        A strictly validated string, possibly containing line breaks.

    Returns
    -------
    str
        The original string with every character preserved.

    Raises
    ------
    ValueError
        If the string is empty or consists entirely of whitespace.
    """
    if not value or value.isspace():
        raise ValueError("Expected nonblank text")
    return value


_Text = Annotated[str, AfterValidator(_nonblank)]
_Target = Literal["premise", "inference", "conclusion"]


class _Record(BaseModel):
    """
    Apply strict, immutable validation to each project record.

    Revalidating instances checks nested values even when a caller passes
    a model assembled through an unchecked construction or copy operation.
    No validation step modifies the supplied instance. Formatted errors
    omit input values. Callers must still keep structured errors private.

    Attributes
    ----------
    model_config : ConfigDict
        Shared settings for field types, unknown keys, assignment and
        validation of previously constructed instances.
    """

    model_config = ConfigDict(
        strict=True,
        extra="forbid",
        frozen=True,
        revalidate_instances="always",
        hide_input_in_errors=True,
    )


class Project(_Record):
    """
    Identify a project independently of its display name.

    Parameters
    ----------
    id : UUID, optional
        Existing project identifier. Omission generates a fresh UUID4.
    name : str
        Required nonblank project name.

    Attributes
    ----------
    id : UUID
        Persistent project identity.
    name : str
        Original display name, including any surrounding spaces.

    Raises
    ------
    pydantic.ValidationError
        If the identifier or name is invalid or an unknown field is supplied.
    """

    id: UUID = Field(default_factory=uuid4)
    name: _Text


class Passage(_Record):
    """
    Retain an exact excerpt and its location in a specified source version.

    All four fields require nonblank text. Validation treats the excerpt
    as data and never opens the source or interprets the location.

    Parameters
    ----------
    source : str
        Name or identifier of the cited source.
    version : str
        Edition or revision used by the contributor.
    locator : str
        Location within that version, such as a page and paragraph.
    text : str
        The submitted excerpt, including whitespace and line endings.

    Attributes
    ----------
    source : str
        Original source identifier.
    version : str
        Original version designation.
    locator : str
        Original passage location.
    text : str
        Unmodified excerpt.

    Raises
    ------
    pydantic.ValidationError
        If a field is absent, blank, of the wrong type or unknown.
    """

    source: _Text
    version: _Text
    locator: _Text
    text: _Text


class Claim(_Record):
    """
    Bind the three parts of one claim to the passage submitted with it.

    Parameters
    ----------
    id : UUID, optional
        Existing claim identifier. Omission generates a fresh UUID4.
    premise : str
        Nonblank starting assertion.
    inference : str
        Nonblank reasoning from the premise to the conclusion.
    conclusion : str
        Nonblank assertion being advanced.
    evidence : Passage
        Required passage or dictionary of passage fields.

    Attributes
    ----------
    id : UUID
        Identity used to address objections.
    premise : str
        Submitted premise.
    inference : str
        Submitted reasoning.
    conclusion : str
        Submitted conclusion.
    evidence : Passage
        Validated passage retained with this claim.

    Raises
    ------
    pydantic.ValidationError
        If a required field is missing, any field or passage is invalid
        or an unknown field is supplied.
    """

    id: UUID = Field(default_factory=uuid4)
    premise: _Text
    inference: _Text
    conclusion: _Text
    evidence: Passage


class Objection(_Record):
    """
    Address one component of a claim with a reason and a passage.

    Parameters
    ----------
    id : UUID, optional
        Existing objection identifier. Omission generates a fresh UUID4.
    claim_id : UUID
        Required identifier of the claim being challenged.
    target : {'premise', 'inference', 'conclusion'}
        Exact component under challenge.
    reason : str
        Nonblank explanation of the objection.
    evidence : Passage
        Required passage or dictionary of passage fields.

    Attributes
    ----------
    id : UUID
        Persistent objection identity.
    claim_id : UUID
        Referenced claim identity.
    target : {'premise', 'inference', 'conclusion'}
        Selected component.
    reason : str
        Original explanation.
    evidence : Passage
        Validated passage retained with this objection.

    Raises
    ------
    pydantic.ValidationError
        If a required field is missing, the target is unknown, any field
        or passage is invalid or an unknown field is supplied.
    """

    id: UUID = Field(default_factory=uuid4)
    claim_id: UUID
    target: _Target
    reason: _Text
    evidence: Passage


class History(_Record):
    """
    Represent an immutable snapshot of a project in the supplied order.

    Every project, claim and objection in the snapshot has a distinct ID.
    Each objection must name a claim in this snapshot.

    Parameters
    ----------
    project : Project
        Project record or dictionary of project fields.
    claims : tuple of Claim
        Required sequence of claims, possibly empty.
    objections : tuple of Objection
        Required sequence of objections, possibly empty.

    Attributes
    ----------
    project : Project
        Validated project identity and name.
    claims : tuple of Claim
        Validated claims in input order.
    objections : tuple of Objection
        Validated objections in input order.

    Raises
    ------
    pydantic.ValidationError
        If a required field is missing, a sequence or record fails validation,
        an unknown field is supplied, an ID repeats or a claim is absent.
    """

    project: Project
    claims: tuple[Claim, ...]
    objections: tuple[Objection, ...]

    @model_validator(mode="after")
    def _check_identities(self) -> Self:
        """
        Check that each objection addresses one unambiguous claim.

        Returns
        -------
        Self
            The unmodified snapshot with distinct record identifiers.

        Raises
        ------
        ValueError
            If an ID occurs on multiple records or an objection refers to
            a claim outside the snapshot.

        Notes
        -----
        Identifier sets keep expected time and temporary space linear in
        the number of records. The supplied record order is preserved.
        """
        claim_ids = {claim.id for claim in self.claims}
        record_ids = claim_ids.union((self.project.id,), (item.id for item in self.objections))
        if len(record_ids) != 1 + len(self.claims) + len(self.objections):
            raise ValueError("Duplicate project record ID")
        if any(item.claim_id not in claim_ids for item in self.objections):
            raise ValueError("Unknown claim ID")
        return self
