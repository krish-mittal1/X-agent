"""Deterministic checks for Codex-prepared social drafts."""

from __future__ import annotations

import re

DEVANAGARI = re.compile(r"[\u0900-\u097F]")


def validate_draft(text: str) -> tuple[bool, list[str]]:
    """Return whether a draft meets the non-negotiable style constraints."""
    failures: list[str] = []
    if "—" in text:
        failures.append("contains em dash")
    if DEVANAGARI.search(text):
        failures.append("contains Devanagari characters")
    return not failures, failures


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser()
    parser.add_argument("text")
    args = parser.parse_args()
    ok, failures = validate_draft(args.text)
    print("PASS" if ok else "REJECT: " + ", ".join(failures))
    raise SystemExit(0 if ok else 1)
