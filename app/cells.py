FLOOR = "0"
WALL = "1"
BARRIER = "2"
ENTRANCE = "3"
EXIT = "4"
SPAWN = "5"
CHECKPOINT = "6"

CELL_NAMES = {
    FLOOR: "floor",
    WALL: "wall",
    BARRIER: "barrier",
    ENTRANCE: "entrance",
    EXIT: "exit",
    SPAWN: "spawn",
    CHECKPOINT: "checkpoint",
}

VALID_CODES = frozenset(CELL_NAMES)

WALKABLE = frozenset({FLOOR, ENTRANCE, EXIT, SPAWN, CHECKPOINT})

PALETTE_ORDER = (FLOOR, WALL, BARRIER, SPAWN, EXIT, ENTRANCE, CHECKPOINT)


def invalid_codes(cells: str) -> set[str]:
    return set(cells) - VALID_CODES


def count_by_code(cells: str) -> dict[str, int]:
    counts = {name: 0 for name in CELL_NAMES.values()}
    for char in cells:
        name = CELL_NAMES.get(char)
        if name is not None:
            counts[name] += 1
    return counts


def to_rows(cells: str, width: int) -> list[str]:
    return [cells[i:i + width] for i in range(0, len(cells), width)]


def at(cells: str, width: int, x: int, y: int) -> str:
    return cells[y * width + x]
