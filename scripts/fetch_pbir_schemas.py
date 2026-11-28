#!/usr/bin/env python3
"""
Download official Microsoft Fabric PBIR JSON schemas (and every schema they
$ref) into PowerBI/_schemas/ so build_pbip.py and the test-suite can validate
report files OFFLINE - including files that Power BI Desktop upgraded to a
newer schema version when you saved the report (e.g. visualContainer 2.12.0).

Files are stored as <name>_<version>.json (e.g. visualContainer_2.12.0.json),
which is the naming build_pbip.validator_store() auto-discovers.

Usage:
  python scripts/fetch_pbir_schemas.py                 # schemas referenced by files on disk
  python scripts/fetch_pbir_schemas.py visualContainer/2.12.0/schema.json
"""

import json
import re
import sys
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCHEMAS = REPO / "PowerBI" / "_schemas"
REPORT_DIR = REPO / "PowerBI" / "Report.Report"
BASE = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/"
REL_RE = re.compile(r"^(?P<name>[A-Za-z]+)/(?P<ver>\d+\.\d+\.\d+)/schema(-embedded)?\.json$")


def local_name(rel: str) -> Path | None:
    m = REL_RE.match(rel)
    if not m:
        return None
    return SCHEMAS / f"{m['name']}_{m['ver']}.json"


def collect_refs(obj, out):
    if isinstance(obj, dict):
        ref = obj.get("$ref")
        if isinstance(ref, str) and not ref.startswith("#"):
            out.add(ref.split("#", 1)[0])
        for v in obj.values():
            collect_refs(v, out)
    elif isinstance(obj, list):
        for v in obj:
            collect_refs(v, out)


def fetch(rel: str, seen: set) -> None:
    if rel in seen:
        return
    seen.add(rel)
    target = local_name(rel)
    if target is None:
        print(f"  skip (unrecognised path): {rel}")
        return
    if target.exists():
        data = json.loads(target.read_text(encoding="utf-8"))
        print(f"  have  {target.name}")
    else:
        url = BASE + rel
        with urllib.request.urlopen(url, timeout=60) as r:
            data = json.loads(r.read().decode("utf-8"))
        target.write_text(json.dumps(data, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"  saved {target.name}  <- {url}")
    refs = set()
    collect_refs(data, refs)
    base_dir = rel.rsplit("/", 1)[0] + "/"
    for ref in refs:
        # resolve "../../x/1.0.0/schema.json" relative to the current schema
        parts = (base_dir + ref).split("/")
        stack = []
        for p in parts:
            if p == "..":
                if stack:
                    stack.pop()
            elif p and p != ".":
                stack.append(p)
        fetch("/".join(stack), seen)


def schemas_on_disk() -> set:
    rels = set()
    for f in REPORT_DIR.rglob("*.json"):
        try:
            s = json.loads(f.read_text(encoding="utf-8")).get("$schema", "")
        except Exception:
            continue
        if s.startswith(BASE):
            rels.add(s[len(BASE):])
    return rels


def main(argv):
    rels = set(argv) if argv else schemas_on_disk()
    seen = set()
    for rel in sorted(rels):
        print(f"{rel}:")
        fetch(rel, seen)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
