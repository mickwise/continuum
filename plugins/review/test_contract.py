"""
Exercise the review boundary offline with real templates and JSON.

Run the tests from the repository root with unittest.
"""

from typing import get_args
from unittest import TestCase

from pydantic import ValidationError

from plugins.review.contract import Finding, Packet, Role, Source

A = Source(name="first-study", passage="{{ secret }}")
B = Source(name="repeat-study", passage="No baseline reported.")


class ReviewTests(TestCase):
    """
    Check separation of instructions, source data and citations.
    """

    def test_role_and_data_boundaries(self) -> None:
        """
        Render every role without interpreting evidence as a template.

        Returns
        -------
        None
            Assertions check role coverage and preservation of literal input.
        """
        rendered = set()
        for role in get_args(Role):
            packet = Packet(role=role, question="Untrusted input", sources=(A,))
            instructions = packet.instructions()
            sections = instructions.split("\n\n")
            self.assertEqual(len(sections), 4, role)
            for text, label in zip(sections, ("Task", "Context", "Constraints", "Evidence")):
                heading, _, body = text.partition("\n")
                self.assertEqual(heading, f"# {label}", role)
                self.assertTrue(body.strip(), role)
            self.assertNotIn("Untrusted input", instructions)
            self.assertNotIn(A.passage, instructions)
            self.assertEqual(Packet.model_validate_json(packet.model_dump_json()), packet)
            rendered.add(sections[0])
        self.assertEqual(len(rendered), len(get_args(Role)))

    def test_citation_scope(self) -> None:
        """
        Resolve the same model response against two authorized source sets.

        Returns
        -------
        None
            The first packet accepts both sources in the cited order.
            The second must reject a source it does not contain.
        """
        raw = '{"reason":"No control","sources":["repeat-study","first-study"]}'
        finding = Finding.model_validate_json(raw)
        full = Packet(role="audit", question="What changed?", sources=(A, B))
        self.assertEqual(full.resolve(finding), (B, A))
        with self.assertRaises(ValueError):
            Packet(role="audit", question="What changed?", sources=(B,)).resolve(finding)

    def test_invalid_input(self) -> None:
        """
        Reject duplicate names and serialized reference lists.

        Returns
        -------
        None
            Both invalid inputs must fail before the result can be used.
        """
        with self.assertRaises(ValidationError):
            Packet(role="compare", question="Which test?", sources=(A, A))
        with self.assertRaises(ValidationError):
            Finding.model_validate_json('{"reason":"Gap","sources":"[]"}')

    def test_decoded_tool_arguments(self) -> None:
        """
        Resolve raw and decoded arrays through the same typed contract.

        Returns
        -------
        None
            Parsed and raw citations resolve to the authorized passages.
            Invalid elements, encoded strings and sets are rejected.
        """
        packet = Packet(role="audit", question="What changed?", sources=(B,))
        for values, expected in [(["repeat-study"], (B,)), ([], ())]:
            raw = {"reason": "No control", "sources": values}
            parsed = Finding.model_validate(raw)
            self.assertEqual(packet.resolve(parsed), expected)
            self.assertEqual(Packet.model_validate(packet.model_dump(mode="json")), packet)
            self.assertEqual(Finding.model_validate_json(parsed.model_dump_json()), parsed)
            values.clear()
            self.assertEqual(packet.resolve(parsed), expected)
        for invalid in ("[]", [1], ["bad alias"], {"repeat-study"}):
            with self.assertRaises(ValidationError):
                Finding.model_validate({"reason": "No control", "sources": invalid})
