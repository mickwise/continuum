"""
Validate original JSON bytes before a decoder can discard repeated keys.

Both transports use the same rules. Only input syntax and shape belong
here. The database enforces saved identities and relational constraints.
"""

import json

from pydantic import BaseModel


def _unique(pairs: list[tuple[str, object]]) -> None:
    """
    Check the keys of one JSON object after escape decoding.

    Parameters
    ----------
    pairs : list of tuple of str and object
        Members in wire order, including repeated names.

    Returns
    -------
    None
        Discard this temporary object. The typed parser reads the original.

    Raises
    ------
    ValueError
        Any name repeats, including through a Unicode escape.
    """
    if len({key for key, _ in pairs}) != len(pairs):
        raise ValueError("Duplicate JSON key")


def parse_record[T: BaseModel](raw: bytes, model: type[T]) -> T:
    """
    Decode one unambiguous record using Pydantic's strict JSON mode.

    Parameters
    ----------
    raw : bytes
        Original UTF-8 request or file, before ordinary JSON decoding.
    model : type of pydantic.BaseModel
        Expected record type, selected by the application.

    Returns
    -------
    T
        A validated instance retaining the submitted text.

    Raises
    ------
    ValueError
        Invalid UTF-8, malformed or ambiguous JSON, or invalid fields.
        Clients must redact the validation input in diagnostics.
    """
    try:
        json.loads(raw.decode("utf-8"), object_pairs_hook=_unique)
    except (ValueError, RecursionError):
        raise ValueError("Expected UTF-8 JSON with unique keys") from None
    return model.model_validate_json(raw)
