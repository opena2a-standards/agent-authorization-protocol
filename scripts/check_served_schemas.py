#!/usr/bin/env python3
"""Check that the schema URLs serve the schema set this repository holds.

The `$id` of each schema in schemas/ is the URL it is published at, and it stays the same
when the schema changes, so the URL alone does not say which revision a reader gets.
schemas/schema-set.json does: it names the set and gives, for each schema, its URL, its
file and the SHA-256 of its bytes. The set name is the version of AAP-SPEC.md, `+`, and
the first 12 hexadecimal digits of the SHA-256 of the list, so it changes whenever a
schema is added, removed, moved or edited.

For each URL of the set, the check reads the bytes served there and fails when the URL
does not resolve or when the bytes are not those of the set. It then validates the
example corpus against the served schemas, never against the local files:

  - each example that schemas/examples-map.json maps to a schema;
  - each claim set and each JWS General JSON token in examples/tokens/;
  - the JOSE header of each compact token in examples/tokens/;
  - each member of the `examples` keyword of a schema in schemas/.

Run:
  python3 scripts/check_served_schemas.py             # read each URL over the network
  python3 scripts/check_served_schemas.py --dir SITE  # read a built site: the URL path under SITE
  python3 scripts/check_served_schemas.py --write     # rewrite schemas/schema-set.json

Exit code 0 = each URL serves the bytes of the set and accepts its examples. CI does not
read the network; scripts/test_check_served_schemas.py runs the check on local copies.
"""

import argparse
import base64
import hashlib
import http.client
import json
import pathlib
import sys
import urllib.parse
import urllib.request

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))

import check_version_labels  # noqa: E402

try:
    from jsonschema import Draft202012Validator
except ImportError:
    Draft202012Validator = None

ROOT = pathlib.Path(__file__).resolve().parent.parent
MANIFEST = "schemas/schema-set.json"
TOKENS = "examples/tokens"
TIMEOUT_SECONDS = 20
MAX_BYTES = 1024 * 1024


def build_manifest(root=ROOT):
    """Return the manifest of the schemas in `root`."""
    schemas = []
    for path in sorted((root / "schemas").glob("*.schema.json")):
        raw = path.read_bytes()
        schemas.append({
            "id": json.loads(raw)["$id"],
            "file": path.relative_to(root).as_posix(),
            "sha256": hashlib.sha256(raw).hexdigest(),
        })
    spec = (root / check_version_labels.SPEC).read_text(encoding="utf-8")
    _, line = check_version_labels.version_line(spec)
    version = check_version_labels.VERSION.fullmatch(line.rstrip()).group(1)
    listing = "".join(f"{s['id']} {s['sha256']}\n" for s in schemas)
    digest = hashlib.sha256(listing.encode("utf-8")).hexdigest()
    return {"set": f"{version}+{digest[:12]}", "schemas": schemas}


def render(manifest):
    return json.dumps(manifest, indent=2) + "\n"


def corpus(root=ROOT):
    """Return (name, schema file, instance) for each example of the corpus."""
    import validate_examples

    found = []
    mapped = json.loads((root / "schemas/examples-map.json").read_text(encoding="utf-8"))
    for entry in mapped:
        block = validate_examples.extract_block(root / entry["file"], entry["heading"])
        found.append((f"{entry['file']} @ {entry['heading']}", entry["schema"],
                      json.loads(block)))
    for path in sorted((root / TOKENS).iterdir()):
        name = path.relative_to(root).as_posix()
        if path.name.endswith(".claims.json"):
            kind = path.name.split("-")[0]
            found.append((name, f"schemas/{kind}-claims-v1.schema.json",
                          json.loads(path.read_text(encoding="utf-8"))))
        elif path.name.endswith(".general.json"):
            found.append((name, "schemas/jws-general-v1.schema.json",
                          json.loads(path.read_text(encoding="utf-8"))))
        elif path.suffix == ".jwt":
            header = path.read_text(encoding="utf-8").split(".")[0]
            header += "=" * (-len(header) % 4)
            found.append((f"{name} (header)", "schemas/jose-header-v1.schema.json",
                          json.loads(base64.urlsafe_b64decode(header))))
    for path in sorted((root / "schemas").glob("*.schema.json")):
        name = path.relative_to(root).as_posix()
        schema = json.loads(path.read_text(encoding="utf-8"))
        for index, instance in enumerate(schema.get("examples", [])):
            found.append((f"{name} examples[{index}]", name, instance))
    return found


def fetch_url(url):
    """Return the bytes served at `url`; an error status raises OSError."""
    with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as response:
        raw = response.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise OSError(f"more than {MAX_BYTES} bytes")
    return raw


def fetch_from(site):
    """Return a function that reads the path of a URL under the directory `site`."""
    def fetch(url):
        return (site / urllib.parse.urlsplit(url).path.lstrip("/")).read_bytes()
    return fetch


def check(fetch, root=ROOT):
    """Print one line per URL and per schema's examples; return the number of failures."""
    manifest = json.loads((root / MANIFEST).read_text(encoding="utf-8"))
    examples = corpus(root)
    failures = accepted = 0
    print(f"schema set {manifest['set']}")
    for entry in manifest["schemas"]:
        url = entry["id"]
        try:
            raw = fetch(url)
        except (OSError, http.client.HTTPException) as exc:
            print(f"FAIL  {url}: does not resolve: {exc}")
            failures += 1
            continue
        digest = hashlib.sha256(raw).hexdigest()
        if digest == entry["sha256"]:
            print(f"OK    {url}")
        else:
            print(f"FAIL  {url}: serves sha256 {digest}, the set has {entry['sha256']}")
            failures += 1
        try:
            schema = json.loads(raw)
            Draft202012Validator.check_schema(schema)
        except Exception as exc:  # noqa: BLE001 - served bytes can fail in any way; report it
            print(f"FAIL  {url}: does not serve a JSON Schema: {type(exc).__name__}")
            failures += 1
            continue
        validator = Draft202012Validator(schema)
        for name, file, instance in examples:
            if file != entry["file"]:
                continue
            if validator.is_valid(instance):
                accepted += 1
            else:
                print(f"FAIL  {url}: rejects {name}")
                failures += 1
    print(f"served schemas accept {accepted} of {len(examples)} examples; {failures} failure(s)")
    return failures


def main(argv=None):
    parser = argparse.ArgumentParser(description="Check the served schemas against the set.")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--dir", type=pathlib.Path, metavar="SITE",
                       help="read a built site from this directory in place of the network")
    group.add_argument("--write", action="store_true", help=f"rewrite {MANIFEST}")
    args = parser.parse_args(argv)
    if args.write:
        (ROOT / MANIFEST).write_text(render(build_manifest()), encoding="utf-8")
        print(f"wrote {MANIFEST}")
        return 0
    if Draft202012Validator is None:
        print("error: the 'jsonschema' package is required (pip install jsonschema)")
        return 2
    return 1 if check(fetch_from(args.dir) if args.dir else fetch_url) else 0


if __name__ == "__main__":
    sys.exit(main())
