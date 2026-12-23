#!/usr/bin/env python3
"""Tests that the policy the worked example tells a reader to copy loads as printed.

Section 2 of examples/orders-db-exchange.md opens with a JSON block labeled as
the policy to copy: a list of grant bindings in the keys the policy loader of the
reference implementation reads. The tests check that it is the first fenced block
of the section and carries its label, that each of its keys and values is one the
loader accepts, and that it states the same binding as the YAML block in the policy
grammar of broker profile Section 7.1 printed after it.

The rules in `refusal` are a copy of the loader's, for the fields the policy uses:
`src/broker/grant-policy.ts` at the commit test_resolve_key_spelling.py names. One
more test gives the block, as printed, to the released loader. It runs where Node.js
is on the path and the package is installed in node_modules/ (which git ignores),
and is skipped elsewhere, CI included:

    npm install --no-save --no-package-lock --ignore-scripts secretless-ai@0.23.0

Run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""

import json
import pathlib
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import test_resolve_key_spelling as spelling  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parent.parent
NAME = "examples/orders-db-exchange.md"
HEADING = "## 2. What the broker holds (configuration, never on the wire)"
LABEL = "**Policy to copy.**"

PACKAGE = "secretless-ai"
RELEASE = "0.23.0"

MATCH_KEYS = {"trustClass", "minTrustLevel", "oasbLevel"}
MODES = {"retrieve", "assume", "exchange"}
MAX_TTL_SECONDS = 12 * 60 * 60

# Loads the bindings on stdin and prints, for an ATX at each OASB level, whether the
# grant is allowed, and the two values the resolver reads under the loader's own keys.
LOAD = """
const { GrantPolicy } = require("%s");
const policy = new GrantPolicy(JSON.parse(require("fs").readFileSync(0, "utf8")));
const evaluate = (oasbLevel) => policy.evaluate("orders-db", {
  signedCapabilities: true, capabilities: ["acme.com/orders:read"], trustLevel: 3, oasbLevel,
});
const { providerId, ttlSeconds } = evaluate("L2").binding.resolve;
console.log(JSON.stringify({
  L1: evaluate("L1").allowed, L2: evaluate("L2").allowed, providerId, ttlSeconds,
}));
""" % PACKAGE


def section():
    """The text of Section 2 of the worked example."""
    text = (ROOT / NAME).read_text(encoding="utf-8")
    return text[text.index(HEADING):text.index("\n## 3. ")]


def first_block():
    """The text before the first fenced block of Section 2, its language and its content."""
    return re.search(r"\A(.*?)^```(\w*)\n(.*?)^```$", section(), flags=re.M | re.S).groups()


def refusal(binding):
    """Why the reference loader refuses a binding, or None when it loads."""
    if set(binding) != {"grant", "match", "resolve"}:
        return "binding keys"
    match, resolve = binding["match"], binding["resolve"]
    for key in match:
        if key not in MATCH_KEYS:
            return f"match.{key}"
    for key in resolve:
        if key not in spelling.REFERENCE_KEYS:
            return f"resolve.{key}"
    if not match.get("trustClass"):
        return "match.trustClass"
    if not re.fullmatch(r"(>=\s*)?L[123]", match.get("oasbLevel", "L1")):
        return "match.oasbLevel"
    if resolve.get("mode") not in MODES:
        return "resolve.mode"
    for key in spelling.REQUIRED_KEYS:
        if not isinstance(resolve.get(key), str) or not resolve[key]:
            return f"resolve.{key}"
    ttl = resolve.get("ttlSeconds")
    if type(ttl) is not int or not 0 < ttl <= MAX_TTL_SECONDS:
        return "resolve.ttlSeconds"
    return None


def released_loader():
    """True when Node.js and the release the example names are installed for this checkout."""
    manifest = ROOT / "node_modules" / PACKAGE / "package.json"
    return (shutil.which("node") is not None and manifest.is_file()
            and json.loads(manifest.read_text(encoding="utf-8"))["version"] == RELEASE)


class OrdersPolicyLoadsTest(unittest.TestCase):
    def policy(self):
        before, language, block = first_block()
        self.assertEqual(language, "json", "the first block of Section 2 is not the policy to copy")
        self.assertIn(LABEL, before)
        return json.loads(block)

    def test_the_first_block_is_a_labeled_policy_the_loader_accepts(self):
        policy = self.policy()
        self.assertEqual([binding["grant"] for binding in policy], [spelling.GRANT])
        self.assertEqual([refusal(binding) for binding in policy], [None])

    def test_the_example_names_the_release_the_policy_loads_into(self):
        self.assertIn(f"`{PACKAGE}` {RELEASE}", " ".join(section().split()))

    def test_the_policy_states_the_binding_of_the_grammar_block(self):
        binding = self.policy()[0]
        block = spelling.binding(NAME)
        resolve = dict(spelling.reference_spelling(spelling.resolve_entries(block)))
        self.assertEqual({key: str(value) for key, value in binding["resolve"].items()}, resolve)
        match = re.findall(r'^    (\w+): "?([^"\s]+)"?', block[:block.index("  resolve:")], re.M)
        self.assertEqual(binding["match"], dict(match))

    def test_a_policy_in_the_grammar_spelling_is_refused(self):
        binding = self.policy()[0]
        for key, value, accepted in (("provider", "orders-idp", "providerId"),
                                     ("ttl", "300s", "ttlSeconds")):
            with self.subTest(key=key):
                resolve = {k: v for k, v in binding["resolve"].items() if k != accepted}
                self.assertEqual(refusal(dict(binding, resolve={**resolve, key: value})),
                                 f"resolve.{key}")

    @unittest.skipUnless(released_loader(), f"{PACKAGE} {RELEASE} is not in node_modules/")
    def test_the_released_loader_loads_the_block_and_decides_on_it(self):
        run = subprocess.run(["node", "-e", LOAD], cwd=ROOT, input=first_block()[2],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(json.loads(run.stdout), {
            "L1": False, "L2": True, "providerId": "orders-idp", "ttlSeconds": 300,
        })


if __name__ == "__main__":
    unittest.main()
