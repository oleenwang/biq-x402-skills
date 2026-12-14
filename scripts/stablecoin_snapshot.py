#!/usr/bin/env python3
"""Pay $0.02 for the BIQ stablecoin snapshot.

Thin wrapper around ``skills/biq-stablecoin-snapshot/scripts/stablecoin_snapshot.py``.

Usage:
    export X402_PRIVATE_KEY=0x...
    python scripts/stablecoin_snapshot.py
"""

from __future__ import annotations

import os
import runpy
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
TARGET = os.path.join(
    HERE, "..", "skills", "biq-stablecoin-snapshot", "scripts", "stablecoin_snapshot.py"
)

if __name__ == "__main__":
    sys.argv[0] = TARGET
    runpy.run_path(os.path.abspath(TARGET), run_name="__main__")
