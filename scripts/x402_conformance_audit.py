#!/usr/bin/env python3
"""Audit x402 sellers: paid roster plus a free local conformance probe.

Thin wrapper around
``skills/biq-x402-conformance-audit/scripts/x402_conformance_audit.py``.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/x402_conformance_audit.py
    python scripts/x402_conformance_audit.py --free --url https://example.com/api/x
"""

from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(
    HERE, "..", "skills", "biq-x402-conformance-audit", "scripts",
    "x402_conformance_audit.py",
)

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(os.path.abspath(TARGET), run_name="__main__")
