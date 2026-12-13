"""
Exercise project snapshots independently of the application and storage.

Invented timetable entries distinguish the order and exact text of two
versions. Fixed UUIDs distinguish the challenged claim from its alternative.
All examples run in memory without opening a file or starting a service.
"""

import json
from uuid import UUID

import pytest
from pydantic import ValidationError

from continuum.project.models import Claim, History, Objection, Passage, Project


_PLAN = {
    "source": "  Cafe\u0301 timetable ",
    "version": " draft ",
    "locator": " line 1\t",
    "text": "  Café opens at noon.\r\n",
}
_CHANGE = {**_PLAN, "version": "final", "text": "\tOpening delayed to 13:00.\n "}
_CLAIM = {
    "id": UUID(int=3),
    "premise": "The draft lists noon.",
    "inference": "The draft was adopted.",
    "conclusion": "Opening is at noon.",
}
_OBJECTION = {
    "id": UUID(int=4),
    "claim_id": _CLAIM["id"],
    "target": "inference",
    "reason": "The final timetable changes the opening time.",
}
_RECORDS = ((Claim, _CLAIM), (Objection, _OBJECTION))


def test_single_passage_inputs() -> None:
    """
    Read legacy objects without retaining a second representation.

    Returns
    -------
    None
        Both models must accept a passage instance, a dictionary and its
        JSON representation. Every output must use the same ordered form.

    Raises
    ------
    AssertionError
        A value changed, a singleton stayed unwrapped or a link appeared.
    """
    note = Passage.model_validate(_PLAN)
    for model, fields in _RECORDS:
        raw = json.dumps({**fields, "evidence": _PLAN}, default=str)
        record = model.model_validate_json(raw)
        assert record.evidence == (note,)
        for value in (note, _PLAN, (note,)):
            assert model.model_validate({**fields, "evidence": value}) == record
        assert json.loads(record.model_dump_json())["evidence"] == [_PLAN]
    assert Objection.model_validate({**_OBJECTION, "evidence": note}).counterclaim_id is None


def test_ordered_evidence_round_trip() -> None:
    """
    Keep each version and repeated passage in its submitted position.

    Returns
    -------
    None
        Editing the original decoded list must leave a frozen tuple with
        the original contents. A JSON round trip must retain all fields.

    Raises
    ------
    AssertionError
        The model retained mutable input or changed the submitted text,
        version, multiplicity or order.
    """
    for model, fields in _RECORDS:
        passages = [_CHANGE.copy(), _CHANGE.copy(), _PLAN.copy()]
        record = model.model_validate({**fields, "evidence": passages})
        passages[0]["text"] = "Later edit"
        passages.clear()
        assert isinstance(record.evidence, tuple)
        with pytest.raises(ValidationError):
            setattr(record.evidence[0], "text", "Replacement")
        raw = record.model_dump_json()
        assert json.loads(raw)["evidence"] == [_CHANGE, _CHANGE, _PLAN]
        assert model.model_validate_json(raw) == record


def test_every_passage_is_required_and_revalidated() -> None:
    """
    Reject empty, unordered and partially invalid evidence.

    Returns
    -------
    None
        A valid first entry cannot mask an invalid second entry, even
        when its fields were changed through an unchecked model copy.
        Python whitespace includes the file separator U+001C.
    """
    note = Passage.model_validate(_PLAN)
    blank = note.model_copy(update={"text": "\u001c"})
    for model, fields in _RECORDS:
        for evidence in (None, (), [], {note}, "[]", (note, blank), [note, {}]):
            with pytest.raises(ValidationError):
                model.model_validate({**fields, "evidence": evidence})
        for evidence in ([], [_PLAN, {**_CHANGE, "text": " \t\n\u2003"}]):
            with pytest.raises(ValidationError):
                model.model_validate_json(json.dumps({**fields, "evidence": evidence}, default=str))


def test_competing_argument_in_one_snapshot() -> None:
    """
    Link a challenge to a separate cited claim without losing either account.

    Returns
    -------
    None
        Both references, both claims and the objection's own evidence
        must survive validation of the serialized history.

    Raises
    ------
    AssertionError
        The snapshot lost a record, reversed a link or changed evidence.
    """
    initial = Claim.model_validate({**_CLAIM, "evidence": _PLAN})
    rival = Claim(
        id=UUID(int=2),
        premise="The final timetable lists 13:00.",
        inference="The final timetable supersedes the draft.",
        conclusion="Opening is at 13:00.",
        evidence=Passage.model_validate(_CHANGE),
    )
    challenge = Objection.model_validate(
        {**_OBJECTION, "counterclaim_id": rival.id, "evidence": (_PLAN, _CHANGE)}
    )
    history = History(
        project=Project(name="Timetable"), claims=(initial, rival), objections=(challenge,)
    )
    restored = History.model_validate_json(history.model_dump_json())
    assert restored.claims == (initial, rival)
    assert restored.objections == (challenge,)
    assert challenge.claim_id == initial.id
    assert challenge.counterclaim_id == rival.id
    assert challenge.evidence == initial.evidence + rival.evidence


def test_competing_claim_must_be_distinct_and_local() -> None:
    """
    Require a different claim in the same standalone snapshot.

    Returns
    -------
    None
        A self-link must fail on the objection alone. A project ID,
        objection ID or absent ID must fail when resolving claim membership.
        An unchecked copy cannot bypass the distinctness rule.
    """
    project = Project(name="Timetable")
    initial = Claim.model_validate({**_CLAIM, "evidence": _PLAN})
    fields = {**_OBJECTION, "evidence": _CHANGE}
    with pytest.raises(ValidationError):
        Objection.model_validate({**fields, "counterclaim_id": initial.id})
    for wrong in (project.id, _OBJECTION["id"], UUID(int=5)):
        challenge = Objection.model_validate({**fields, "counterclaim_id": wrong})
        with pytest.raises(ValidationError):
            History(project=project, claims=(initial,), objections=(challenge,))
    self_link = Objection.model_validate(fields).model_copy(update={"counterclaim_id": initial.id})
    with pytest.raises(ValidationError):
        History(project=project, claims=(initial,), objections=(self_link,))
