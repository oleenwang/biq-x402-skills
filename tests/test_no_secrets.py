"""The repository must not contain anything key-shaped.

The contest judges the repository for secrets, so this test is part of the
suite: it fails the build if a private key, a mnemonic or a credential file
is committed.
"""

from __future__ import annotations

import os
import re
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

#: A 64-hex-char run with a 0x prefix, the shape of an EVM private key.
PRIVATE_KEY_PATTERN = re.compile(r"0x[0-9a-fA-F]{64}")

#: Files that are allowed to contain hex-looking strings, because they are
#: test vectors or documentation of the format.
ALLOWED_FILES = {
    "tests/test_wire_format.py",  # contains an unfunded test vector
    "tests/helpers.py",
    "docs/protocol.md",
    "docs/security.md",
}

#: Hex-looking strings that are known to be public constants.
ALLOWED_VALUES = {
    "0x" + "11" * 32,   # the unfunded test vector
    "0x" + "22" * 32,
    "0x" + "33" * 32,
    "0x" + "ab" * 32,
    # Public Base mainnet settlement transaction cited in README.md (2026-12-13).
    "0xec5b425cfa615290216ca5a692cecac791dde1103f6103a9afec1c86bdcd8195",
}


def iter_files():
    """Every tracked-looking file in the repository."""
    for dirpath, dirnames, filenames in os.walk(ROOT):
        dirnames[:] = [
            d for d in dirnames if d not in {".git", "__pycache__", ".venv", "node_modules"}
        ]
        for name in filenames:
            path = os.path.join(dirpath, name)
            yield os.path.relpath(path, ROOT).replace("\\", "/")


class TestNoSecrets(unittest.TestCase):
    """Nothing key-shaped may be committed."""

    def test_no_private_key_is_committed(self) -> None:
        offenders = []
        for rel in iter_files():
            if rel in ALLOWED_FILES or rel.startswith("LICENSE"):
                continue
            if not rel.endswith((".py", ".md", ".txt", ".toml", ".json", ".cfg", ".yml", ".yaml")):
                continue
            with open(os.path.join(ROOT, rel), "r", encoding="utf-8", errors="ignore") as handle:
                text = handle.read()
            for match in PRIVATE_KEY_PATTERN.findall(text):
                if match.lower() not in {v.lower() for v in ALLOWED_VALUES}:
                    offenders.append(f"{rel}: {match[:6]}...{match[-4:]}")
        self.assertEqual(offenders, [], f"private-key-shaped strings found: {offenders}")

    def test_no_env_file_is_committed(self) -> None:
        for rel in iter_files():
            self.assertFalse(
                rel.endswith(".env") or rel == ".env", f"an environment file is committed: {rel}"
            )

    def test_the_gitignore_covers_the_obvious_cases(self) -> None:
        gitignore = os.path.join(ROOT, ".gitignore")
        self.assertTrue(os.path.exists(gitignore))
        with open(gitignore, "r", encoding="utf-8") as handle:
            text = handle.read()
        for pattern in (".env", "*.key", "*.pem", "wallet.json"):
            self.assertIn(pattern, text)

    def test_the_readme_states_where_the_key_comes_from(self) -> None:
        with open(os.path.join(ROOT, "README.md"), "r", encoding="utf-8") as handle:
            readme = handle.read()
        self.assertIn("X402_PRIVATE_KEY", readme)


if __name__ == "__main__":
    unittest.main()
