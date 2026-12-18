#!/usr/bin/env python3
"""Combine three paid Blockchain IQ reads into one grounded asset verdict.

Thin wrapper around ``skills/biq-asset-verdict/scripts/asset_verdict.py``.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/asset_verdict.py --asset SOL
"""

from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(
    HERE, "..", "skills", "biq-asset-verdict", "scripts", "asset_verdict.py"
)

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(os.path.abspath(TARGET), run_name="__main__")
