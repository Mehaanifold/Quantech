"""Stable text fingerprints across Git checkouts on Windows and Linux."""

import hashlib
from pathlib import Path


def text_sha256(path: Path) -> str:
    """Ignore line-ending differences while retaining every other input byte."""
    data = path.read_bytes().replace(b"\r\n", b"\n").replace(b"\r", b"\n")
    return hashlib.sha256(data).hexdigest()
