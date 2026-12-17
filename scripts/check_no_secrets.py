#!/usr/bin/env python3
"""Scan the repository for anything key-shaped.

Exit code 0 means clean, 1 means something was found. Run it before
publishing:

    python scripts/check_no_secrets.py
"""

from __future__ import annotations

import os
import re
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

PRIVATE_KEY = re.compile(r"0x[0-9a-fA-F]{64}")
#: Public on-chain settlement hashes cited in the README / docs. A transaction
#: hash is not a secret (it is already public on Basescan); listing the exact
#: hash keeps the key-shaped heuristic from flagging this documentation.
PUBLIC_TX_HASHES = {
    "0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195",
}
SCAN_SUFFIXES = (".py", ".md", ".txt", ".toml", ".json", ".cfg", ".yml", ".yaml", ".env")
SKIP_DIRS = {".git", "__pycache__", ".venv", "venv", "node_modules", ".pytest_cache"}


def main() -> int:
    """Scan and report."""
    findings: list[str] = []
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            path = os.path.join(dirpath, name)
            rel = os.path.relpath(path, ROOT).replace("\\", "/")
            if rel == "scripts/check_no_secrets.py":
                continue
            if name == ".env" or name.endswith(".key") or name.endswith(".pem"):
                findings.append(f"{rel}: a credential file is present")
                continue
            if not name.endswith(SCAN_SUFFIXES):
                continue
            try:
                with open(path, "r", encoding="utf-8", errors="ignore") as handle:
                    text = handle.read()
            except OSError:
                continue
            for match in PRIVATE_KEY.findall(text):
                if match.lower() in PUBLIC_TX_HASHES:
                    continue
                findings.append(f"{rel}: a 32-byte hex value is present ({match[:8]}...)")

    if findings:
        print("possible secrets found:")
        for finding in findings:
            print(f"  {finding}")
        return 1
    print("no secrets found")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
