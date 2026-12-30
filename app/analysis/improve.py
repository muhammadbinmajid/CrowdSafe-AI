from ..cells import BARRIER, EXIT, FLOOR, WALL
from ..engine.grid import Grid
from ..engine.layout import inspect

MAX_WIDEN_REACH = 8


class _Plan:
    def __init__(self, grid: Grid):
        self.width = grid.width
        self.height = grid.height
        self.cells = list(grid.cells)
        self.grid = grid
        self.changes: list[dict] = []
        self.touched: set[tuple[int, int]] = set()

    def at(self, x: int, y: int) -> str | None:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return None
        return self.cells[y * self.width + x]

    def set(self, x: int, y: int, code: str) -> bool:
        if not (0 <= x < self.width and 0 <= y < self.height):
            return False
        index = y * self.width + x
        if self.cells[index] == code:
            return False
        self.cells[index] = code
        self.touched.add((x, y))
        return True

    def note(self, title: str, detail: str) -> None:
        self.changes.append({"title": title, "detail": detail, "drawn": True})

    def as_string(self) -> str:
        return "".join(self.cells)


def improve(grid: Grid, recommendations: list[dict]) -> dict | None:
    plan = _Plan(grid)
    notes: list[dict] = []

    for item in recommendations:
        drawn = _apply(plan, item)
        if not drawn:
            notes.append({
                "title": item["title"],
                "detail": item["action"],
                "drawn": False,
            })

    if not plan.changes:
        return None

    candidate = Grid(plan.width, plan.height, plan.as_string())
    report = inspect(candidate)
    if not report["ok"]:
        return None

    return {
        "width": plan.width,
        "height": plan.height,
        "cells": plan.as_string(),
        "changed_cells": sorted(list(cell) for cell in plan.touched),
        "changes": plan.changes + notes,
    }


def _apply(plan: _Plan, item: dict) -> bool:
    title = item["title"]
    evidence = item.get("evidence") or {}

    if title.startswith("Widen exit") or title.startswith("Widen entrance"):
        return _widen_doorway(plan, item, evidence)
    if "entrance is not being used as an exit" in title:
        return _open_entrances_as_exits(plan, evidence)
    if "gap at" in title:
        return _widen_gap(plan, evidence)
    return False


def _widen_doorway(plan: _Plan, item: dict, evidence: dict) -> bool:
    door_id = evidence.get("exit_id")
    wanted = evidence.get("proposed_width")
    is_exit = "exit" in item["title"]
    doorways = plan.grid.exits if is_exit else plan.grid.entrances
    door = next((d for d in doorways if d.id == door_id), None)
    if door is None or not wanted or wanted <= door.width:
        return False

    code = EXIT if is_exit else plan.at(*door.cells[0])
    cells = sorted(door.cells)
    horizontal = len({y for _, y in cells}) == 1
    axis = (1, 0) if horizontal else (0, 1)

    added = 0
    low, high = cells[0], cells[-1]
    for step in range(1, MAX_WIDEN_REACH + 1):
        if door.width + added >= wanted:
            break
        for anchor, direction in ((high, 1), (low, -1)):
            if door.width + added >= wanted:
                break
            x = anchor[0] + axis[0] * step * direction
            y = anchor[1] + axis[1] * step * direction
            if plan.at(x, y) != WALL:
                continue
            if plan.set(x, y, code):
                added += 1

    if not added:
        return False

    word = "Exit" if is_exit else "Entrance"
    plan.note(
        f"{word} {door_id} widened from {door.width} m to {door.width + added} m",
        f"{added} m of wall either side of it opened up.",
    )
    return True


def _open_entrances_as_exits(plan: _Plan, evidence: dict) -> bool:
    changed = 0
    for x, y in plan.grid.entrance_cells:
        if plan.set(x, y, EXIT):
            changed += 1
    if not changed:
        return False
    plan.note(
        f"{changed} m of entrance marked as exit",
        "No building work: the doors exist and are wide enough already.",
    )
    return True


def _widen_gap(plan: _Plan, evidence: dict) -> bool:
    at = evidence.get("at")
    if not at:
        return False
    x, y = at

    horizontal = _run_length(plan, x, y, 1, 0)
    vertical = _run_length(plan, x, y, 0, 1)
    axis = (1, 0) if horizontal <= vertical else (0, 1)

    opened = 0
    for code in (BARRIER, WALL):
        for direction in (1, -1):
            nx = x + axis[0] * direction
            ny = y + axis[1] * direction
            if nx in (0, plan.width - 1) or ny in (0, plan.height - 1):
                continue
            if plan.at(nx, ny) != code:
                continue
            if plan.set(nx, ny, FLOOR):
                opened += 1
                break
        if opened:
            break

    if not opened:
        return False

    was = min(horizontal, vertical)
    plan.note(
        f"Gap at {x}, {y} widened from {was} m to {was + opened} m",
        "The narrower side of the passage opened out by one metre.",
    )
    return True


def _run_length(plan: _Plan, x: int, y: int, dx: int, dy: int) -> int:
    from ..cells import WALKABLE

    length = 1
    for direction in (1, -1):
        step = 1
        while True:
            cell = plan.at(x + dx * step * direction, y + dy * step * direction)
            if cell not in WALKABLE:
                break
            length += 1
            step += 1
    return length
