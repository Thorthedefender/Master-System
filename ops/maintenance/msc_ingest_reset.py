#!/usr/bin/env python3
"""Compatibility entrypoint for the canonical scoped ingest reset.

The destructive reset implementation lives in reset_ingest_state.py. This file
is retained so older maintenance commands do not invoke a weaker legacy reset.
For normal Tower operation use deploy/unraid/reset-ingest.sh, which also runs
the full pre-reset MSC backup and service stop/readiness sequence.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

_CANONICAL_PATH = Path(__file__).with_name("reset_ingest_state.py")
_CANONICAL_SPEC = importlib.util.spec_from_file_location("msc_reset_ingest_state_canonical", _CANONICAL_PATH)
if _CANONICAL_SPEC is None or _CANONICAL_SPEC.loader is None:
    raise RuntimeError(f"unable to load canonical reset helper: {_CANONICAL_PATH}")
canonical = importlib.util.module_from_spec(_CANONICAL_SPEC)
_CANONICAL_SPEC.loader.exec_module(canonical)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Compatibility wrapper for the canonical MSC ingest reset."
    )
    parser.add_argument("--data-root", default="/msc-data")
    parser.add_argument(
        "--quarantine-root",
        default="",
        help="Defaults to <data-root>/reset-quarantine/ingest.",
    )
    parser.add_argument("--stamp", default="")
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--confirm", default="")
    parser.add_argument(
        "--backup-payload",
        action="store_true",
        help="Compatibility flag; canonical reset quarantines the ingest payload tree.",
    )
    parser.add_argument(
        "--keep-receipt-sandbox",
        action="store_true",
        help="Unsupported by the canonical clean reset.",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.keep_receipt_sandbox:
        raise SystemExit(
            "--keep-receipt-sandbox is not supported by the canonical clean reset; "
            "receipt-sandbox state must be rebuilt with the ingest run"
        )

    data_root = Path(args.data_root).resolve()
    if not data_root.is_dir():
        raise SystemExit(f"MSC data root does not exist: {data_root}")

    quarantine_root = (
        Path(args.quarantine_root).resolve()
        if args.quarantine_root
        else data_root / "reset-quarantine" / "ingest"
    )
    stamp = args.stamp.strip() or canonical.utc_stamp()
    plan = canonical.build_plan(data_root, quarantine_root, stamp)

    if not args.apply:
        print(
            json.dumps(
                {
                    **plan,
                    "applied": False,
                    "compatibility_entrypoint": True,
                    "canonical_helper": "ops/maintenance/reset_ingest_state.py",
                },
                indent=2,
                sort_keys=True,
            )
        )
        return 0

    if args.confirm != canonical.CONFIRM_PHRASE:
        raise SystemExit(
            f"refusing destructive reset: --confirm {canonical.CONFIRM_PHRASE} is required"
        )

    result = canonical.apply_reset(plan)
    result["compatibility_entrypoint"] = True
    result["canonical_helper"] = "ops/maintenance/reset_ingest_state.py"
    print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
