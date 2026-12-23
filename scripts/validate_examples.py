#!/usr/bin/env python3
"""Validate the spec's inline JSON examples against the repo's JSON Schemas.

Reads schemas/examples-map.json, a list of entries:
    { "file": "core.md",
      "heading": "### 1.1 ATX schema",
      "schema": "schemas/atx-credential-v1.1.schema.json" }

For each entry: find the heading line in the file, take the first fenced
```json block after it, parse it, and validate it against the schema.
Also metaschema-checks every schemas/*.schema.json, runs check_naming.py
(first use of the name AIM in every Markdown document and Internet-Draft source),
check_status_claims.py (rejects "as of" followed by a date or by "the date of
this revision" or "this writing", an unscoped "no implementation", "no
reference implementation" or "none of the implementations", and a status stated
with "yet", such as "not yet" or "no reference implementation yet"),
check_references.py (AAP-SPEC.md and its newest Internet-Draft render agree
on reference classes), check_requirement_references.py (no sentence with a
requirement keyword cites an RFC its document lists only as informative),
check_section_citations.py (each citation it reads, a
family document named next to a section number, resolves and says which text it
means, and in each Markdown document other than the specification and the broker
profile each number written after "Section", "Sections", "§" or "§§" names its
document, and each broker profile section cited after the flow of
examples/orders-db-exchange.md is the one about its subject), check_raw_html.py (no HTML tag, such as an angle-bracket placeholder, in
Markdown prose), check_spelling.py (American spelling of the -our and -ise
word families in every Markdown document and Internet-Draft source) and
check_version_labels.py (the version line of AAP-SPEC.md and of the broker
profile says "plus unreleased changes" while the [Unreleased] section of
CHANGELOG.md records a change), and runs the unit tests in scripts/
(test_*.py), so CI runs them.

Formats (date-time, uuid) are treated as annotations, not assertions, matching
library defaults across implementations; structural keywords (type, enum,
pattern, required) carry the contract.

Exit code 0 = all schemas well-formed, all mapped examples valid, every
document expands the name AIM at first use, the specification, README.md and
schemas/README.md use none of the wordings check_status_claims.py rejects, the specification
and its newest render agree on reference classes, no requirement cites an
informative-only RFC, every citation
check_section_citations.py reads resolves, each number after "Section" or "§" in a
Markdown document other than the specification and the broker profile names its
document, the paragraph after the worked example's flow cites the broker profile
section about each of its subjects, no Markdown prose carries an HTML
tag, every document uses the American spelling check_spelling.py reads, each
version line says whether main carries unreleased changes, and every unit test
passes.
"""

import json
import pathlib
import sys
import unittest

import check_naming
import check_raw_html
import check_status_claims
import check_references
import check_requirement_references
import check_section_citations
import check_spelling
import check_version_labels

try:
    from jsonschema import Draft202012Validator
except ImportError:
    print("error: the 'jsonschema' package is required (pip install jsonschema)")
    sys.exit(2)

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"


def extract_block(md_path: pathlib.Path, heading: str) -> str:
    text, error = check_naming.read_text(md_path)
    if error:
        raise SystemExit(f"error: {md_path}: {error}")
    lines = text.splitlines()
    try:
        start = next(i for i, line in enumerate(lines) if line.strip() == heading)
    except StopIteration:
        raise SystemExit(f"error: heading {heading!r} not found in {md_path}")
    in_block = False
    block: list[str] = []
    for line in lines[start + 1:]:
        if not in_block and line.strip() == "```json":
            in_block = True
            continue
        if in_block:
            if line.strip() == "```":
                return "\n".join(block)
            block.append(line)
        elif line.startswith("#") and not block:
            raise SystemExit(
                f"error: no ```json block between {heading!r} and the next heading in {md_path}"
            )
    raise SystemExit(f"error: unterminated ```json block after {heading!r} in {md_path}")


def run_unit_tests(start_dir: pathlib.Path = SCRIPTS) -> int:
    """Run the unit tests (test_*.py) in start_dir and return the number of failures.

    Finding no test at all counts as one failure, so a moved or renamed test file
    cannot drop the tests from CI.
    """
    suite = unittest.TestLoader().discover(
        str(start_dir), pattern="test_*.py", top_level_dir=str(start_dir)
    )
    result = unittest.TextTestRunner(stream=sys.stdout, verbosity=1).run(suite)
    if result.testsRun == 0:
        print(f"unit tests FAIL  no test_*.py tests found in {start_dir}")
        return 1
    failed = len(result.failures) + len(result.errors) + len(result.unexpectedSuccesses)
    if failed:
        print(f"unit tests FAIL  {failed} of {result.testsRun} failed")
    else:
        print(f"unit tests OK    {result.testsRun} passed")
    return failed


def main() -> int:
    failures = 0

    schema_files = sorted((ROOT / "schemas").glob("*.schema.json"))
    if not schema_files:
        print("error: no schemas/*.schema.json found")
        return 1
    for sf in schema_files:
        schema = json.loads(sf.read_text(encoding="utf-8"))
        try:
            Draft202012Validator.check_schema(schema)
            print(f"schema OK      {sf.relative_to(ROOT)}")
        except Exception as exc:  # noqa: BLE001 - report and fail
            print(f"schema INVALID {sf.relative_to(ROOT)}: {exc}")
            failures += 1

    map_path = ROOT / "schemas" / "examples-map.json"
    entries = json.loads(map_path.read_text(encoding="utf-8")) if map_path.exists() else []
    for entry in entries:
        md = ROOT / entry["file"]
        schema_path = ROOT / entry["schema"]
        raw = extract_block(md, entry["heading"])
        try:
            instance = json.loads(raw)
        except json.JSONDecodeError as exc:
            print(f"example INVALID JSON  {entry['file']} @ {entry['heading']!r}: {exc}")
            failures += 1
            continue
        validator = Draft202012Validator(json.loads(schema_path.read_text(encoding="utf-8")))
        errors = sorted(validator.iter_errors(instance), key=lambda e: e.json_path)
        if errors:
            print(f"example FAIL   {entry['file']} @ {entry['heading']!r} vs {entry['schema']}")
            for err in errors:
                print(f"    {err.json_path}: {err.message}")
            failures += 1
        else:
            print(f"example OK     {entry['file']} @ {entry['heading']!r}")

    failures += check_naming.check()
    failures += check_status_claims.check()
    failures += check_references.check()
    failures += check_requirement_references.check()
    failures += check_section_citations.check()
    failures += check_raw_html.check()
    failures += check_spelling.check()
    failures += check_version_labels.check()
    failures += run_unit_tests()

    if failures:
        print(f"\n{failures} failure(s)")
        return 1
    print(
        "\nall schemas and mapped examples valid; first use of AIM expanded; "
        "no rejected implementation-status wording; reference classes agree; "
        "no requirement cites an informative-only RFC; "
        "section citations resolve; no HTML tag in Markdown prose; American spelling; "
        "version lines name the unreleased changes; unit tests pass"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
