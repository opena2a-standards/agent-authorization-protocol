#!/usr/bin/env python3
"""Tests that the status of the reference daemon is stated here and not deferred elsewhere.

Whether a daemon started by `secretless broker` serves `POST /grant`, and whether the
reference broker mints standalone Delegation Assertions, was said to be "recorded in the
reference implementation's repository", which holds no such statement. The section
"Status of the daemon" of docs/reference-implementation.md states both, for a named
version and commit. The tests check that no document of this repository uses the
deferring wording, that each document that pointed to the reference repository for
either answer links to that section, and that the section names a version, a commit,
the answer on `POST /grant` and the answer on standalone Delegation Assertions.

Run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""

import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent

RECORD = "docs/reference-implementation.md"
HEADING = "## Status of the daemon"
ANCHOR = "reference-implementation.md#status-of-the-daemon"

# The documents that deferred one of the two answers to the reference repository.
POINTERS = (
    "README.md",
    "AAP-BROKER-PROFILE.md",
    "AAP-SPEC.md",
    "schemas/README.md",
    "docs/use-cases.md",
)

# The wording that defers a status to the reference repository, also when it is split
# across lines or by a blockquote marker.
SEP = r"(?:\s|>)+"
DEFERRAL = re.compile(
    rf"recorded{SEP}in{SEP}the{SEP}reference{SEP}implementation", re.IGNORECASE)


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def section(text, heading):
    """The text under `heading`, up to the next heading of the same or a higher level."""
    start = text.find(f"\n{heading}\n")
    if start < 0:
        raise AssertionError(f"{RECORD} has no heading {heading!r}")
    body = text[start + len(heading) + 2:]
    level = len(heading) - len(heading.lstrip("#"))
    end = re.search(rf"^#{{1,{level}}} ", body, re.MULTILINE)
    return body[:end.start()] if end else body


class DaemonStatusRecordTest(unittest.TestCase):
    def test_no_document_defers_to_the_reference_repository(self):
        for name in (*POINTERS, RECORD):
            with self.subTest(document=name):
                self.assertIsNone(DEFERRAL.search(read(name)))

    def test_each_pointer_leads_to_the_section(self):
        for name in POINTERS:
            with self.subTest(document=name):
                self.assertIn(ANCHOR, read(name))

    def test_section_names_a_version_and_a_commit(self):
        status = section(read(RECORD), HEADING)
        self.assertRegex(status, r"\b\d+\.\d+\.\d+\b")
        self.assertRegex(status, r"commit `[0-9a-f]{7,40}`")

    def test_section_answers_both_questions(self):
        status = section(read(RECORD), HEADING)
        self.assertIn("`POST /grant`", status)
        self.assertIn("404", status)
        self.assertIn("Delegation Assertions", status)
        self.assertRegex(status, r"\bNot minted\b|\bMinted\b")

    def test_deferring_wording_is_detected(self):
        self.assertIsNotNone(DEFERRAL.search(
            "whether a given release constructs it is recorded in the reference\n"
            "> implementation's repository"))
        self.assertIsNone(DEFERRAL.search(
            "is stated in docs/reference-implementation.md"))

    def test_section_ends_at_the_next_heading(self):
        text = "# Page\n\n## Status of the daemon\n\nbody\n\n### Detail\n\nmore\n\n## Next\n\nother\n"
        self.assertEqual(section(text, HEADING), "\nbody\n\n### Detail\n\nmore\n\n")


if __name__ == "__main__":
    unittest.main()
