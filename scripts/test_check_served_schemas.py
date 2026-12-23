#!/usr/bin/env python3
"""Tests for the schema set manifest and for the check of the served schemas.

schemas/schema-set.json must be the manifest of the schemas in schemas/, so a schema
cannot change without the set taking a new name, and schemas/README.md must link each URL
of the set. The other tests copy the schemas to a temporary directory laid out as the
site, and run scripts/check_served_schemas.py on it: the copy passes; a copy without the
discovery schema fails as a URL that does not resolve; and a copy that serves an older
CGT schema under the same `$id` fails on its bytes and on each example it rejects. No
test reads the network.

Run: python3 -m unittest discover -s scripts -p 'test_*.py'
"""

import contextlib
import io
import json
import pathlib
import sys
import tempfile
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import check_served_schemas  # noqa: E402

NEEDS_JSONSCHEMA = unittest.skipUnless(
    check_served_schemas.Draft202012Validator,
    "the 'jsonschema' package is required (pip install jsonschema)")

ROOT = check_served_schemas.ROOT
BASE = "https://specs.opena2a.org/schemas/aap/"
DISCOVERY = "discovery-v1.schema.json"
CGT = "cgt-claims-v1.schema.json"


class ManifestTests(unittest.TestCase):
    def setUp(self):
        path = ROOT / check_served_schemas.MANIFEST
        self.text = path.read_text(encoding="utf-8")
        self.manifest = json.loads(self.text)

    def test_manifest_is_current(self):
        self.assertEqual(
            self.text, check_served_schemas.render(check_served_schemas.build_manifest()),
            "run python3 scripts/check_served_schemas.py --write")

    def test_each_id_is_the_url_of_its_file(self):
        for entry in self.manifest["schemas"]:
            with self.subTest(file=entry["file"]):
                self.assertEqual(entry["id"], BASE + pathlib.Path(entry["file"]).name)

    def test_readme_links_each_url(self):
        readme = (ROOT / "schemas/README.md").read_text(encoding="utf-8")
        for entry in self.manifest["schemas"]:
            with self.subTest(url=entry["id"]):
                self.assertIn(f"]({entry['id']})", readme)

    def test_set_name_changes_with_a_schema(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = pathlib.Path(tmp)
            (root / "schemas").mkdir()
            (root / "AAP-SPEC.md").write_bytes((ROOT / "AAP-SPEC.md").read_bytes())
            for entry in self.manifest["schemas"]:
                (root / entry["file"]).write_bytes((ROOT / entry["file"]).read_bytes())
            self.assertEqual(check_served_schemas.build_manifest(root), self.manifest)
            with (root / "schemas" / CGT).open("ab") as file:
                file.write(b"\n")
            self.assertNotEqual(check_served_schemas.build_manifest(root)["set"],
                                self.manifest["set"])


@NEEDS_JSONSCHEMA
class ServedSchemasTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.site = pathlib.Path(tmp.name)
        self.served = self.site / "schemas" / "aap"
        self.served.mkdir(parents=True)
        for path in (ROOT / "schemas").glob("*.schema.json"):
            (self.served / path.name).write_bytes(path.read_bytes())

    def run_check(self):
        """Return the exit code of the check on the site, and the lines it prints."""
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = check_served_schemas.main(["--dir", str(self.site)])
        return code, output.getvalue().splitlines()

    def test_corpus_has_an_example_for_each_schema(self):
        manifest = check_served_schemas.build_manifest()
        self.assertEqual({file for _, file, _ in check_served_schemas.corpus()},
                         {entry["file"] for entry in manifest["schemas"]})

    def test_site_that_serves_the_set_passes(self):
        code, lines = self.run_check()
        self.assertEqual(code, 0, lines)
        total = len(check_served_schemas.corpus())
        self.assertEqual(
            lines[-1], f"served schemas accept {total} of {total} examples; 0 failure(s)")

    def test_missing_schema_fails(self):
        (self.served / DISCOVERY).unlink()
        code, lines = self.run_check()
        failed = [line for line in lines if line.startswith("FAIL")]
        self.assertEqual(code, 1)
        self.assertEqual(len(failed), 1, failed)
        self.assertIn(f"{BASE}{DISCOVERY}: does not resolve", failed[0])

    def test_older_schema_under_the_same_id_fails(self):
        schema = json.loads((self.served / CGT).read_text(encoding="utf-8"))
        # The CGT schema before the domain-prefixed trust classes.
        schema["properties"]["trust_class"] = {
            "type": "string", "pattern": "^[a-z0-9_-]+:[a-z0-9_-]+$"}
        (self.served / CGT).write_text(json.dumps(schema), encoding="utf-8")
        code, lines = self.run_check()
        failed = [line for line in lines if line.startswith("FAIL")]
        rejected = [name for name, file, _ in check_served_schemas.corpus()
                    if file == f"schemas/{CGT}"]
        self.assertEqual(code, 1)
        self.assertIn(f"{BASE}{CGT}: serves sha256", failed[0])
        self.assertEqual(failed[1:], [f"FAIL  {BASE}{CGT}: rejects {name}" for name in rejected])

    def test_page_that_is_not_a_schema_fails(self):
        (self.served / DISCOVERY).write_text("<!doctype html>", encoding="utf-8")
        code, lines = self.run_check()
        self.assertEqual(code, 1)
        self.assertTrue(any("does not serve a JSON Schema" in line for line in lines), lines)


if __name__ == "__main__":
    unittest.main()
