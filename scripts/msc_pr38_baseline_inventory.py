#!/usr/bin/env python3
"""Pin and inventory PR38's three-node source baseline without importing runtime."""
from __future__ import annotations

import argparse
import ast
from hashlib import sha1
from html.parser import HTMLParser
import json
from pathlib import Path, PurePosixPath
import re

MAX_FILE_BYTES = 2_000_000
NODES = ("calendar", "financial", "people")
ROUTE_PREFIXES = ("/api/calendar", "/api/financial", "/api/identity",
                  "/api/ingest/people", "/master/calendar", "/master/financial", "/master/people")
PIN_FILE = "docs/planning/pr38/BASELINE_INPUTS_01.json"


def blob_sha(raw: bytes) -> str:
    return sha1(b"blob " + str(len(raw)).encode("ascii") + b"\0" + raw).hexdigest()


def read_input(root: Path, name: str) -> bytes:
    path = PurePosixPath(name)
    if not name or path.is_absolute() or ".." in path.parts or "\\" in name:
        raise ValueError("invalid inventory input path")
    current = root
    for part in path.parts:
        current = current / part
        if current.is_symlink():
            raise ValueError("aliased inventory input")
    if not current.is_file() or current.stat().st_size > MAX_FILE_BYTES:
        raise ValueError("missing or oversized inventory input")
    return current.read_bytes()


def verify_inputs(root: Path, pins: dict) -> dict[str, bytes]:
    if not isinstance(pins, dict) or not pins:
        raise ValueError("missing inventory pins")
    result = {}
    for name, expected in sorted(pins.items()):
        if not isinstance(expected, str) or not re.fullmatch(r"[0-9a-f]{40}", expected):
            raise ValueError("invalid inventory pin")
        raw = read_input(root, name)
        if blob_sha(raw) != expected:
            raise ValueError("inventory source drift: " + name)
        result[name] = raw
    return result


def route_literals(raw: bytes) -> list[dict]:
    syntax = ast.parse(raw)
    rows = []
    for cls in (n for n in syntax.body if isinstance(n, ast.ClassDef) and n.name == "H"):
        for fn in (n for n in cls.body if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))):
            seen = set()
            for n in ast.walk(fn):
                if isinstance(n, ast.Constant) and isinstance(n.value, str):
                    s = n.value
                    if any(s == p or s.startswith(p + "/") or s.startswith(p + "?") for p in ROUTE_PREFIXES):
                        if "\n" not in s and len(s) <= 200:
                            seen.add(s)
            if seen:
                rows.append({"handler": fn.name, "line": fn.lineno, "literals": sorted(seen)})
    return sorted(rows, key=lambda row: row["handler"])


def schema_literals(raw: bytes) -> dict:
    syntax = ast.parse(raw)
    strings = [n.value for n in ast.walk(syntax) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
    ddl = "\n".join(strings)
    tables = re.findall(r"\bCREATE\s+TABLE\s+IF\s+NOT\s+EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)", ddl, re.I)
    indexes = re.findall(r"\bCREATE\s+(?:UNIQUE\s+)?INDEX\s+IF\s+NOT\s+EXISTS\s+([A-Za-z_][A-Za-z0-9_]*)", ddl, re.I)
    alters = re.findall(r"\bALTER\s+TABLE\s+([A-Za-z_][A-Za-z0-9_]*)", ddl, re.I)
    methods = [f"{n.name}.{m.name}" for n in syntax.body if isinstance(n, ast.ClassDef)
               for m in n.body if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef)) and not m.name.startswith("_")]
    return {"table_literals": sorted(set(tables)), "index_literals": sorted(set(indexes)),
            "alter_table_literals": sorted(set(alters)), "public_method_names": sorted(methods)}


class Controls(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = set()

    def handle_starttag(self, tag, attrs):
        for name, value in attrs:
            if name == "id" and value:
                self.ids.add(value)


def build(root: Path) -> dict:
    manifest = json.loads(read_input(root, PIN_FILE))
    data = verify_inputs(root, manifest["paths"])
    contracts = {}
    for node in NODES:
        contract = json.loads(data[f"apps/master-system/route-contracts/{node}-route.json"])
        html = Controls()
        html.feed(data[f"apps/master-system/web/routes/master/{node}/index.html"].decode())
        contracts[node] = {"route": contract["route"], "status": contract["status"],
                           "declared_runtime": contract["runtime"],
                           "html_ids": sorted(html.ids),
                           "known_gap_or_planned_next": contract.get("known_gap", contract.get("planned_next", []))}
    stores = {name: schema_literals(raw) for name, raw in data.items()
              if name.startswith("services/") and name.endswith(".py") and not name.endswith("__init__.py")}
    tests = {}
    for name, raw in data.items():
        if name.startswith("tests/"):
            tests[name] = sorted({n.name for n in ast.walk(ast.parse(raw))
                                  if isinstance(n, ast.FunctionDef) and n.name.startswith("test_")})
    return {
        "transaction": "PR38-01", "baseline": manifest,
        "source_contracts": contracts, "store_schema_source_candidates": stores,
        "runtime_route_literal_candidates": route_literals(data["server_runtime.py"]),
        "test_case_names": tests,
        "evidence_boundary": "Static source inventory only; route literals, DDL and test names do not prove runtime registration, database contents, or successful tests.",
        "runtime_imported": False, "database_opened": False, "host_accepted": False,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[1])
    args = ap.parse_args()
    print(json.dumps(build(args.root), indent=2, sort_keys=True))


if __name__ == "__main__":
    main()
