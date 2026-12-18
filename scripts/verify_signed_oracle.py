#!/usr/bin/env python3
"""Verify a Blockchain IQ Signed Oracle report.

Thin wrapper around ``skills/biq-signed-oracle/scripts/verify_signed_oracle.py``.

Usage (free, offline):
    python scripts/verify_signed_oracle.py
    python scripts/verify_signed_oracle.py --log 2026-12-18
Live ($0.03 USDC on Base):
    export X402_PRIVATE_KEY=0x...
    python scripts/verify_signed_oracle.py --live cbBTC
"""

from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(
    HERE, "..", "skills", "biq-signed-oracle", "scripts", "verify_signed_oracle.py"
)

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(os.path.abspath(TARGET), run_name="__main__")
