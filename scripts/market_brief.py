#!/usr/bin/env python3
"""Pay $0.01 for the BIQ market brief.

Thin wrapper around ``skills/biq-market-brief/scripts/market_brief.py``.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/market_brief.py
"""

from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(
    HERE, "..", "skills", "biq-market-brief", "scripts", "market_brief.py"
)

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(os.path.abspath(TARGET), run_name="__main__")
