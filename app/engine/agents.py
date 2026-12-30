import random
from dataclasses import dataclass, field

from .grid import Grid, Point
from .pathfinding import astar, distance_field


@dataclass
class Agent:
    id: int
    x: int
    y: int
    speed: float
    exit_id: int | None
    path: list[Point] = field(default_factory=list)
    path_index: int = 0

    credit: float = 0.0

    tick_exited: int | None = None

    target: Point | None = None
    waiting: bool = False
    seated: bool = False
    tick_arrived: int | None = None

    is_vip: bool = False
    cleared: bool = True
    tick_cleared: int | None = None

    blocked_ticks: int = 0
    total_blocked: int = 0
    last_reroute_tick: int = -10_000

    @property
    def position(self) -> Point:
        return (self.x, self.y)

    @property
    def has_left(self) -> bool:
        return self.tick_exited is not None

    @property
    def is_inside(self) -> bool:
        return not self.waiting and not self.has_left

    @property
    def is_stranded(self) -> bool:
        return not self.waiting and not self.path and not self.has_left

    def next_cell(self) -> Point | None:
        if self.path_index + 1 >= len(self.path):
            return None
        return self.path[self.path_index + 1]


def spawn_agents(grid: Grid, count: int, speed: float, cell_capacity: int,
                 rng: random.Random) -> list[Agent]:
    slots = [cell for cell in grid.spawn_cells for _ in range(cell_capacity)]
    if count > len(slots):
        raise ValueError(
            f"{count} agents will not fit: {len(grid.spawn_cells)} spawn cells "
            f"hold at most {len(slots)} at capacity {cell_capacity}"
        )

    rng.shuffle(slots)
    chosen = slots[:count]
    chosen.sort(key=lambda cell: (cell[1], cell[0]))

    return [
        Agent(id=index, x=cell[0], y=cell[1], speed=speed, exit_id=None)
        for index, cell in enumerate(chosen)
    ]


def exit_distance_fields(grid: Grid) -> dict[int, dict[Point, int]]:
    return {exit_.id: distance_field(grid, list(exit_.cells)) for exit_ in grid.exits}


def assign_exits(grid: Grid, agents: list[Agent], fields: dict[int, dict[Point, int]],
                 speed: float = 1.0, balanced: bool = False) -> None:
    widths = {exit_.id: exit_.width for exit_ in grid.exits}
    planned = {exit_.id: 0 for exit_ in grid.exits}

    for agent in agents:
        best_id = None
        best_cost = None
        for exit_id, field_ in fields.items():
            distance = field_.get(agent.position)
            if distance is None:
                continue
            cost = distance / speed
            if balanced:
                cost = max(cost, planned[exit_id] / widths[exit_id])
            if best_cost is None or cost < best_cost:
                best_id, best_cost = exit_id, cost
        agent.exit_id = best_id
        if best_id is not None:
            planned[best_id] += 1


def plan_routes(grid: Grid, agents: list[Agent]) -> None:
    by_exit = {exit_.id: exit_ for exit_ in grid.exits}
    cache: dict[tuple[Point, int], list[Point] | None] = {}

    for agent in agents:
        if agent.exit_id is None:
            agent.path = []
            continue
        key = (agent.position, agent.exit_id)
        if key not in cache:
            cache[key] = astar(grid, agent.position, by_exit[agent.exit_id].cells)
        path = cache[key]
        agent.path = list(path) if path else []
        agent.path_index = 0


class RoutePlanner:
    def __init__(self, grid: Grid, cost, epoch_length: int = 10):
        self.grid = grid
        self.cost = cost
        self.epoch_length = epoch_length
        self._cache: dict[tuple[Point, int, int], list[Point] | None] = {}
        self.searches = 0

    def route(self, position: Point, exit_id: int, tick: int) -> list[Point] | None:
        epoch = tick // self.epoch_length
        key = (position, exit_id, epoch)
        if key not in self._cache:
            goal = next(e for e in self.grid.exits if e.id == exit_id)
            self._cache[key] = astar(self.grid, position, goal.cells, cost=self.cost)
            self.searches += 1
            if len(self._cache) > 4000:
                self._cache = {k: v for k, v in self._cache.items() if k[2] == epoch}
        return self._cache[key]


def places_in(cells: list[Point], count: int, cell_capacity: int,
              rng: random.Random, what: str) -> list[Point]:
    slots = [cell for cell in cells for _ in range(cell_capacity)]
    if count > len(slots):
        raise ValueError(
            f"{count} people will not fit in the {what}: {len(cells)} cells "
            f"hold at most {len(slots)} at capacity {cell_capacity}"
        )
    rng.shuffle(slots)
    chosen = slots[:count]
    chosen.sort(key=lambda cell: (cell[1], cell[0]))
    return chosen


def arrival_targets(grid: Grid, count: int, cell_capacity: int,
                    rng: random.Random) -> list[Point]:
    slots = [cell for cell in grid.spawn_cells for _ in range(cell_capacity)]
    if count > len(slots):
        raise ValueError(
            f"{count} people will not fit: {len(grid.spawn_cells)} spawn cells "
            f"hold at most {len(slots)} at capacity {cell_capacity}"
        )
    rng.shuffle(slots)
    chosen = slots[:count]
    chosen.sort(key=lambda cell: (cell[1], cell[0]))
    return chosen


def assign_entrances(grid: Grid, agents: list[Agent],
                     fields: dict[int, dict[Point, int]]) -> None:
    for agent in agents:
        best_id, best = None, None
        for entrance_id, field_ in fields.items():
            distance = field_.get(agent.target)
            if distance is None:
                continue
            if best is None or distance < best:
                best_id, best = entrance_id, distance
        agent.exit_id = best_id
