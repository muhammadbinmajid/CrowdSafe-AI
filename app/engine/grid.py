from dataclasses import dataclass

from ..cells import CHECKPOINT, ENTRANCE, EXIT, SPAWN, WALKABLE

NEIGHBOUR_OFFSETS = ((0, -1), (1, 0), (0, 1), (-1, 0))

Point = tuple[int, int]


@dataclass(frozen=True)
class Doorway:
    id: int
    cells: tuple[Point, ...]

    @property
    def width(self) -> int:
        return len(self.cells)


Exit = Doorway


class Grid:
    def __init__(self, width: int, height: int, cells: str):
        if len(cells) != width * height:
            raise ValueError(
                f"Expected {width * height} cells for {width}x{height}, got {len(cells)}"
            )
        self.width = width
        self.height = height
        self.cells = cells

        self.spawn_cells = self._cells_matching(SPAWN)
        self.entrance_cells = self._cells_matching(ENTRANCE)
        self.exit_cells = self._cells_matching(EXIT)
        self.exits = self._group_into_doorways(self.exit_cells)
        self.entrances = self._group_into_doorways(self.entrance_cells)

        self.checkpoint_cells = self._cells_matching(CHECKPOINT)
        self.checkpoints = self._group_into_doorways(self.checkpoint_cells)

        self.restricted_cells = self._find_restricted()
        self.restricted_spawn_cells = [
            cell for cell in self.spawn_cells if cell in self.restricted_cells
        ]
        self.general_spawn_cells = [
            cell for cell in self.spawn_cells if cell not in self.restricted_cells
        ]

    @classmethod
    def from_venue(cls, venue: dict) -> "Grid":
        return cls(venue["width"], venue["height"], venue["cells"])

    def in_bounds(self, x: int, y: int) -> bool:
        return 0 <= x < self.width and 0 <= y < self.height

    def at(self, x: int, y: int) -> str:
        return self.cells[y * self.width + x]

    def is_walkable(self, x: int, y: int) -> bool:
        return self.in_bounds(x, y) and self.cells[y * self.width + x] in WALKABLE

    def neighbours(self, x: int, y: int) -> list[Point]:
        found = []
        for dx, dy in NEIGHBOUR_OFFSETS:
            nx, ny = x + dx, y + dy
            if self.is_walkable(nx, ny):
                found.append((nx, ny))
        return found

    def _cells_matching(self, code: str) -> list[Point]:
        found = []
        start = 0
        while True:
            index = self.cells.find(code, start)
            if index == -1:
                return found
            found.append((index % self.width, index // self.width))
            start = index + 1

    def _group_into_doorways(self, cells: list[Point]) -> list[Doorway]:
        remaining = set(cells)
        exits: list[Doorway] = []

        for cell in cells:
            if cell not in remaining:
                continue
            component: list[Point] = []
            stack = [cell]
            remaining.discard(cell)
            while stack:
                x, y = stack.pop()
                component.append((x, y))
                for dx, dy in NEIGHBOUR_OFFSETS:
                    neighbour = (x + dx, y + dy)
                    if neighbour in remaining:
                        remaining.discard(neighbour)
                        stack.append(neighbour)
            component.sort(key=lambda p: (p[1], p[0]))
            exits.append(Doorway(id=len(exits) + 1, cells=tuple(component)))

        return exits

    def _find_restricted(self) -> set[Point]:
        if not self.checkpoints:
            return set()

        seeds = self.entrance_cells or self.exit_cells
        if not seeds:
            return set()

        blocked = set(self.checkpoint_cells)
        public = set()
        stack = [cell for cell in seeds if cell not in blocked]
        public.update(stack)

        while stack:
            x, y = stack.pop()
            for dx, dy in NEIGHBOUR_OFFSETS:
                neighbour = (x + dx, y + dy)
                if neighbour in public or neighbour in blocked:
                    continue
                if not self.is_walkable(*neighbour):
                    continue
                public.add(neighbour)
                stack.append(neighbour)

        everywhere = {
            (i % self.width, i // self.width)
            for i, cell in enumerate(self.cells) if cell in WALKABLE
        }
        return everywhere - public - blocked

    @property
    def total_checkpoint_width(self) -> int:
        return sum(station.width for station in self.checkpoints)

    @property
    def total_entrance_width(self) -> int:
        return sum(door.width for door in self.entrances)

    @property
    def total_exit_width(self) -> int:
        return sum(exit_.width for exit_ in self.exits)

    def exit_for_cell(self, cell: Point) -> Doorway | None:
        for exit_ in self.exits:
            if cell in exit_.cells:
                return exit_
        return None

    def entrance_for_cell(self, cell: Point) -> Doorway | None:
        for door in self.entrances:
            if cell in door.cells:
                return door
        return None

    def checkpoint_for_cell(self, cell: Point) -> Doorway | None:
        for station in self.checkpoints:
            if cell in station.cells:
                return station
        return None
