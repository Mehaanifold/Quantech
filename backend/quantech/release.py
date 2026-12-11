"""Verify the offline research bundle without network access or raw caches."""

import json
from pathlib import Path
from typing import Any

from quantech.config import ROOT
from quantech.fingerprints import text_sha256


def verify_bundle(root: Path = ROOT) -> dict[str, Any]:
    failures: list[str] = []
    checked = 0
    try:
        manifest = json.loads((root / "artifacts/release/manifest.json").read_text(encoding="utf-8"))
        if not isinstance(manifest, dict) or not isinstance(manifest.get("files"), dict) or not manifest["files"]:
            raise ValueError("Empty or invalid release manifest")
        for relative, expected in manifest["files"].items():
            if not isinstance(relative, str) or not isinstance(expected, str) or len(expected) != 64:
                raise ValueError("Invalid fingerprint")
            target = (root / relative).resolve()
            if not target.is_relative_to(root.resolve()) or not target.is_file():
                failures.append(relative + ": missing or invalid path")
            elif text_sha256(target) != expected:
                failures.append(relative + ": checksum mismatch")
            checked += 1
    except (OSError, ValueError, KeyError, TypeError):
        failures.append("release manifest missing or invalid")
    return {"status": "ready" if checked and not failures else "unavailable",
            "checked_files": checked, "failures": failures,
            "scope": "Frozen research bundle integrity; not model approval or source freshness."}
