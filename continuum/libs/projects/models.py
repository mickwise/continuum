"""
Validate immutable project records and their submitted evidence.

Python callers supply UUID objects and ordered tuples of records. Each
record can be a model instance or a dictionary. Evidence also accepts a
decoded list or one legacy passage. JSON output always represents evidence
as a nonempty array. Use `model_validate_json` for UUID strings on the wire.
Validation preserves nonblank text exactly, rejects unknown fields and
rechecks nested records. It performs no I/O and leaves inputs unchanged.

Notes
-----
History checks project-wide identity uniqueness and resolves claim links
within the supplied snapshot. The application handles duplicate JSON keys
before model validation and enforces relationships on persistent writes.
The reader must assess source authenticity and the reasoning behind each
claim or objection.

Examples
--------
A later observation can motivate both an objection and a competing claim.

>>> log = Passage(source="Clock log", version="1", locator="line 1",
...               text="  Started at noon.\\n")
>>> stop = Passage(source="Clock log", version="2", locator="line 2",
...                text="Stopped at 12:10.")
>>> claim = Claim(premise="The clock started at noon.",
...               inference="It ran for the scheduled hour.",
...               conclusion="It stopped at one.", evidence=log)
>>> claim.evidence == (log,)
True
>>> rival = Claim(premise="The log lists a start and a stop.",
...               inference="These times bound the same run.",
...               conclusion="It ran for ten minutes.", evidence=(log, stop))
>>> objection = Objection(claim_id=claim.id, counterclaim_id=rival.id,
...                       target="inference", reason="The run ended early.",
...                       evidence=(stop,))
>>> history = History(project=Project(name="Clocks"), claims=(claim, rival),
...                   objections=(objection,))
>>> restored = History.model_validate_json(history.model_dump_json())
>>> restored == history
True
>>> restored.claims[1].evidence[0].text
'  Started at noon.\\n'
>>> restored.objections[0].counterclaim_id == restored.claims[1].id
True
"""

from typing import Annotated, Literal, Self
from uuid import UUID, uuid4

from pydantic import AfterValidator, BaseModel, BeforeValidator, ConfigDict, Field, model_validator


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

    Notes
    -----
    Python's whitespace definition includes separators such as U+001C.
    Stripping whitespace during validation would alter literal excerpts.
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


def _as_passages(value: object) -> object:
    """
    Adapt a single passage or a decoded array for strict tuple validation.

    Parameters
    ----------
    value : object
        Unvalidated evidence from a claim or objection.

    Returns
    -------
    object
        A one-element tuple for a passage instance or dictionary, or an
        ordered tuple for a list. Other inputs pass through unchanged for
        Pydantic to validate. The caller retains the original input.
    """
    if isinstance(value, (Passage, dict)):
        return (value,)
    if isinstance(value, list):
        return tuple(value)
    return value


_Passages = Annotated[tuple[Passage, ...], Field(min_length=1)]
Evidence = Annotated[
    _Passages,
    BeforeValidator(_as_passages, json_schema_input_type=_Passages | Passage),
]


class Claim(_Record):
    """
    Bind the three parts of one claim to its submitted passages.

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
    evidence : tuple or list of Passage or Passage
        One or more ordered passages. Each can be a dictionary. A single
        passage supplied directly is retained as a one-element tuple.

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
    evidence : tuple of Passage
        Nonempty, immutable passages in the submitted order.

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
    evidence: Evidence


class Objection(_Record):
    """
    Challenge a claim component and optionally cite a competing claim.

    Each objection carries its own reason and evidence. A competing claim
    supplies a separate argument with its own passages. History resolves
    both claim identities when validating a complete snapshot.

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
    evidence : tuple or list of Passage or Passage
        One or more ordered passages. Each can be a dictionary. A single
        passage supplied directly is retained as a one-element tuple.
    counterclaim_id : UUID or None, optional
        Identifier of a different claim advancing a competing argument.
        Defaults to None for a challenge without a competing claim.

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
    evidence : tuple of Passage
        Nonempty, immutable passages in the submitted order.
    counterclaim_id : UUID or None
        Competing claim identity, if supplied.

    Raises
    ------
    pydantic.ValidationError
        If a required field is missing, the target is unknown, both claim
        IDs agree, a field or passage is invalid or an extra key is supplied.
    """

    id: UUID = Field(default_factory=uuid4)
    claim_id: UUID
    target: _Target
    reason: _Text
    evidence: Evidence
    counterclaim_id: UUID | None = None

    @model_validator(mode="after")
    def _distinct_claims(self) -> Self:
        """
        Prevent a claim from serving as its own competing argument.

        Returns
        -------
        Self
            The unmodified objection with zero or one competing claim.

        Raises
        ------
        ValueError
            The competing and challenged claim IDs are identical.
        """
        if self.counterclaim_id == self.claim_id:
            raise ValueError("A counterclaim must differ from the challenged claim")
        return self


class History(_Record):
    """
    Represent an immutable snapshot of a project in the supplied order.

    Every project, claim and objection in the snapshot has a distinct ID.
    Each objection must name a claim in this snapshot. Any counterclaim
    must also appear here as a separate claim with its own evidence.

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
        Resolve both ends of each objection within the supplied history.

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
        for item in self.objections:
            if item.claim_id not in claim_ids:
                raise ValueError("Unknown claim ID")
            if item.counterclaim_id is not None and item.counterclaim_id not in claim_ids:
                raise ValueError("Unknown counterclaim ID")
        return self
