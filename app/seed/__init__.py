from pathlib import Path

VENUES_DIR = Path(__file__).parent / "venues"

CHAR_TO_CODE = {".": "0", "#": "1", "B": "2", "N": "3", "E": "4", "S": "5",
                "C": "6"}
CODE_TO_CHAR = {code: char for char, code in CHAR_TO_CODE.items()}


def _is_comment(line: str) -> bool:
    return not line.strip() or line.startswith("# ") or line.rstrip() == "#"


def parse(text: str, fallback_name: str) -> dict:
    lines = text.splitlines()

    name = fallback_name
    for line in lines:
        if line.startswith("# "):
            name = line[2:].strip()
            break

    rows = [line.rstrip() for line in lines if not _is_comment(line)]
    if not rows:
        raise ValueError("no grid rows")

    width = len(rows[0])
    ragged = [i for i, row in enumerate(rows) if len(row) != width]
    if ragged:
        raise ValueError(f"rows {ragged} are not {width} characters wide")

    unknown = {c for row in rows for c in row} - set(CHAR_TO_CODE)
    if unknown:
        raise ValueError(f"unknown characters: {', '.join(sorted(unknown))}")

    return {
        "name": name,
        "width": width,
        "height": len(rows),
        "cells": "".join(CHAR_TO_CODE[c] for row in rows for c in row),
    }


def load_examples(directory: Path = VENUES_DIR) -> list[dict]:
    venues = []
    for path in sorted(directory.glob("*.txt")):
        try:
            venues.append(parse(path.read_text(encoding="utf-8"), path.stem))
        except ValueError as exc:
            raise ValueError(f"{path.name}: {exc}") from exc
    return venues


def seed_if_empty(app) -> int:
    from ..db import repository

    with app.app_context():
        if repository.count_venues():
            return 0

        added = 0
        for venue in load_examples():
            try:
                repository.create_venue(**venue)
                added += 1
            except Exception:
                app.logger.exception("Could not seed example venue %r", venue["name"])
        if added:
            app.logger.info("Seeded %d example venues", added)
        return added


def to_ascii(venue: dict) -> str:
    cells = venue["cells"]
    width = venue["width"]
    rows = [cells[i:i + width] for i in range(0, len(cells), width)]
    body = "\n".join("".join(CODE_TO_CHAR[c] for c in row) for row in rows)
    return f"# {venue['name']}\n{body}\n"
