#!/usr/bin/env python3
"""Tests that the use cases say which published tokens the aap-conformance verifiers accept.

README.md and docs/use-cases.md point readers to the aap-conformance suite to
check the token bytes in examples/tokens/. The suite's Node and Python
verifiers, at the commit the two documents name, match `trust_class` against
two forms: the capability grammar of AIP Section 4.1, which admits the
domain-prefixed class AAP-SPEC Section 4.2 says a broker should mint, and the
legacy `namespace:action` form. They accept a token that carries no
`trust_class` or one in either form, which is every token in examples/tokens/.
The tests read each token's payload and check that it falls on the accepted
side, that README.md and docs/use-cases.md say the verifiers accept all of the
published tokens at that commit, that docs/use-cases.md, which carries the use
cases in full, names each of them, and that neither document carries the
statements made of the earlier suite commit, whose verifiers matched the legacy
form alone. A regenerated token that the two forms do not admit, or a token
added to or removed from examples/tokens/, fails until the text is changed
with it.

Run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""

import base64
import json
import pathlib
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
TOKENS = ROOT / "examples" / "tokens"
README = "README.md"
# The use cases in full; the README carries a short form of each.
USE_CASES = "docs/use-cases.md"
CGT_SCHEMA = "schemas/cgt-claims-v1.schema.json"

# The aap-conformance commit whose verifiers README.md and docs/use-cases.md describe.
SUITE_COMMIT = "7be1b3b"
# The commit the two documents named before, whose verifiers matched LEGACY alone.
EARLIER_SUITE_COMMIT = "99e213a"
# The two `trust_class` patterns the verifiers at SUITE_COMMIT match
# (TRUST_CLASS_AIP_RE and TRUST_CLASS_LEGACY_RE in verifiers/node/verify.mjs).
AIP = r"^(?:[a-z0-9-]+(?:\.[a-z0-9-]+)+/)?[a-z][a-z0-9_]*:[a-z][a-z0-9_]*$"
LEGACY = r"^[a-z0-9_-]+:[a-z0-9_-]+$"
DOMAIN_PREFIXED = "acme.com/orders:read"
NUMBER_WORDS = {7: "seven", 10: "ten"}


def b64url_json(segment):
    return json.loads(base64.urlsafe_b64decode(segment + "=" * (-len(segment) % 4)))


def payload(path):
    text = path.read_text(encoding="utf-8")
    if path.name.endswith(".jwt"):
        return b64url_json(text.strip().split(".")[1])
    return b64url_json(json.loads(text)["payload"])


def published_tokens():
    """Each token in examples/tokens/, compact or JWS JSON, and its `trust_class` (None if absent)."""
    return {
        path.name: payload(path).get("trust_class")
        for path in sorted(TOKENS.iterdir())
        if path.name.endswith(".jwt") or path.name.endswith(".general.json")
    }


def paragraphs(opening, document):
    """The paragraphs of `document` that start with `opening`."""
    text = (ROOT / document).read_text(encoding="utf-8")
    return [p for p in text.split("\n\n") if p.startswith(opening)]


def paragraph(opening, document):
    """The paragraphs of `document` that start with `opening` and link examples/tokens/."""
    return [p for p in paragraphs(opening, document) if "examples/tokens/" in p]


def accepts(trust_class):
    """Whether the verifiers at SUITE_COMMIT accept a token with this `trust_class`."""
    if trust_class is None:
        return True
    if "\n" in trust_class:
        return False
    return bool(re.fullmatch(AIP, trust_class) or re.fullmatch(LEGACY, trust_class))


class ReadmeTokenStatementTest(unittest.TestCase):
    def setUp(self):
        self.tokens = published_tokens()
        self.accepted = {n for n, tc in self.tokens.items() if accepts(tc)}
        self.rejected = set(self.tokens) - self.accepted
        self.domain_prefixed = {n for n, tc in self.tokens.items() if tc == DOMAIN_PREFIXED}

    def named_tokens(self, text):
        return set(re.findall(r"`([^`]+)`", text)) & set(self.tokens)

    def test_the_verifier_patterns_accept_every_published_token(self):
        self.assertEqual(len(self.tokens), 10)
        self.assertEqual(self.rejected, set())
        self.assertEqual(
            {n for n, tc in self.tokens.items() if tc is None},
            {"ait-v1.jwt", "bac-v1.jwt", "bac-v1.session.jwt"},
        )
        self.assertEqual(len(self.domain_prefixed), 7)
        self.assertEqual(len(self.domain_prefixed) + 3, len(self.tokens))

    def test_the_legacy_pattern_alone_does_not_admit_the_domain_prefixed_class(self):
        # The case the earlier suite commit rejected, and the one the first pattern admits.
        self.assertIsNone(re.fullmatch(LEGACY, DOMAIN_PREFIXED))
        self.assertTrue(accepts(DOMAIN_PREFIXED))
        self.assertTrue(accepts("orders:read"))
        for value in ("acme/orders:read", "orders.read", "orders:read\n"):
            with self.subTest(value=value):
                self.assertFalse(accepts(value))

    def test_the_verifier_patterns_are_the_two_branches_of_the_claim_schema(self):
        schema = json.loads((ROOT / CGT_SCHEMA).read_text(encoding="utf-8"))
        branches = [b["pattern"] for b in schema["properties"]["trust_class"]["anyOf"]]
        self.assertEqual(branches, [AIP, LEGACY])

    def test_both_documents_say_the_suite_accepts_every_published_token(self):
        count = NUMBER_WORDS[len(self.tokens)]
        for document in (README, USE_CASES):
            with self.subTest(document=document):
                found = paragraph("What you can do today:", document)
                self.assertEqual(len(found), 1)
                self.assertIn(f"verifiers at commit `{SUITE_COMMIT}` accept all {count} of them", found[0])
                self.assertIn("byte for byte", found[0])
                self.assertIn("domain-prefixed", found[0])
                self.assertIn("`namespace:action`", found[0])
                self.assertNotIn("reject the", found[0])

    def test_use_cases_name_each_published_token_as_accepted(self):
        found = paragraph("What you can do today:", USE_CASES)
        self.assertEqual(len(found), 1)
        self.assertEqual(self.named_tokens(found[0]), self.accepted)
        self.assertEqual(self.named_tokens(found[0]), set(self.tokens))
        self.assertIn(f"The {NUMBER_WORDS[len(self.domain_prefixed)]} CGT and DA tokens", found[0])
        self.assertIn(f"`{DOMAIN_PREFIXED}`", found[0])
        self.assertIn("conformance.json", found[0])

    def test_readme_links_the_token_list(self):
        found = paragraph("What you can do today:", README)
        self.assertEqual(len(found), 1)
        self.assertEqual(self.named_tokens(found[0]), set())
        self.assertIn(f"]({'./' + USE_CASES}#an-agent-checks-out-with-your-money)", found[0])
        heading = "## An agent checks out with your money"
        self.assertIn(f"\n{heading}\n", (ROOT / USE_CASES).read_text(encoding="utf-8"))

    def test_the_limits_do_not_include_the_trust_class_pattern(self):
        for document in (README, USE_CASES):
            with self.subTest(document=document):
                found = paragraphs("Where it stops today:", document)
                self.assertGreaterEqual(len(found), 1)
                for limit in found:
                    self.assertNotIn("trust_class", limit)
                    self.assertNotIn(f"`{LEGACY}`", limit)
                    self.assertNotIn("CGT and DA tokens", limit)
                    self.assertEqual(self.named_tokens(limit), set())

    def test_the_sources_paragraph_says_the_suite_accepts_every_published_token(self):
        found = paragraph("Why you can check this yourself:", USE_CASES)
        self.assertEqual(len(found), 1)
        count = NUMBER_WORDS[len(self.tokens)]
        self.assertIn(f"all {count} of which those verifiers accept at commit `{SUITE_COMMIT}`", found[0])
        self.assertNotIn("three", found[0])

    def test_neither_document_names_the_earlier_suite_commit(self):
        for document in (README, USE_CASES):
            with self.subTest(document=document):
                text = (ROOT / document).read_text(encoding="utf-8")
                self.assertNotIn(EARLIER_SUITE_COMMIT, text)
                self.assertNotIn("accept three of them", text)
                self.assertNotIn("the three named above", text)
                self.assertNotIn(f"`{LEGACY}` alone", text)

    def test_readme_does_not_call_every_published_token_valid(self):
        for document in (README, USE_CASES):
            with self.subTest(document=document):
                text = (ROOT / document).read_text(encoding="utf-8")
                self.assertFalse("valid token bytes" in text, f'{document} calls examples/tokens/ "the valid token bytes"')


if __name__ == "__main__":
    unittest.main()
