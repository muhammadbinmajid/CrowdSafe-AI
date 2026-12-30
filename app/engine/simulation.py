import random
from dataclasses import dataclass, field

from .agents import (
    Agent, RoutePlanner, arrival_targets, assign_entrances, assign_exits,
    exit_distance_fields, places_in, plan_routes, spawn_agents,
)
from .pathfinding import astar, distance_field
from ..cells import SPAWN
from .density import DensityAccumulator
from .grid import Grid

MIN_SLOW_FACTOR = 0.2

EXIT_THROUGHPUT_PER_CELL = 1

REROUTE_AFTER_BLOCKED_TICKS = 8

REROUTE_COOLDOWN_TICKS = 20

OCCUPANCY_COST_WEIGHT = 4.0

EXIT_SWITCH_MARGIN_TICKS = 10

GIVE_UP_TICKS = 30

CHECKPOINT_THROUGHPUT_PER_CELL = 1

CHECKPOINT_DETOUR_COST = 40.0

QUEUE_HOLD_TICKS = 20

STALL_TICKS = 25


@dataclass
class SimulationConfig:
    mode: str = "evacuation"
    num_agents: int = 150
    speed: float = 1.0
    cell_capacity: int = 3
    max_ticks: int = 600
    seed: int = 42
    entrances_are_exits: bool = False

    vip_count: int = 0

    routing: str = "nearest"
    reroute: bool = True

    def as_dict(self) -> dict:
        return {
            "num_agents": self.num_agents,
            "speed": self.speed,
            "cell_capacity": self.cell_capacity,
            "max_ticks": self.max_ticks,
            "seed": self.seed,
            "entrances_are_exits": self.entrances_are_exits,
            "routing": self.routing,
            "reroute": self.reroute,
            "mode": self.mode,
            "vip_count": self.vip_count,
        }


@dataclass
class SimulationResult:
    mode: str
    status: str
    ticks: int
    agent_count: int
    evacuated: int
    stranded: int
    exit_usage: dict[int, int]
    exit_ticks: list[int | None]
    entrance_usage: dict[int, int] = field(default_factory=dict)
    checkpoint_usage: dict[int, int] = field(default_factory=dict)
    vip_count: int = 0
    vip_clearing_ticks: int | None = None
    stopped_short: int = 0
    reroutes: int = 0
    searches: int = 0
    trace: list[list[int]] = field(default_factory=list)
    density: dict = field(default_factory=dict)

    @property
    def clearing_ticks(self) -> int | None:
        if self.evacuated < self.agent_count - self.stranded:
            return None
        done = [t for t in self.exit_ticks if t is not None]
        return max(done) if done else None


class Simulation:
    def __init__(self, grid: Grid, config: SimulationConfig):
        self.grid = grid
        self.config = config
        self.rng = random.Random(config.seed)

        self.agents = spawn_agents(
            grid, config.num_agents, config.speed, config.cell_capacity, self.rng
        )
        self.fields = exit_distance_fields(grid)
        assign_exits(grid, self.agents, self.fields, speed=config.speed,
                     balanced=config.routing == "balanced")
        plan_routes(grid, self.agents)

        self.occupancy = [0] * (grid.width * grid.height)
        for agent in self.agents:
            self.occupancy[self._index(agent.x, agent.y)] += 1

        self.density = DensityAccumulator(grid)
        self.occupied: set[int] = {
            self._index(a.x, a.y) for a in self.agents
        }

        self.exit_cells = {cell for exit_ in grid.exits for cell in exit_.cells}

        self.heading_for = {exit_.id: 0 for exit_ in grid.exits}
        for agent in self.agents:
            if agent.exit_id is not None and not agent.is_stranded:
                self.heading_for[agent.exit_id] += 1
        self.exit_usage = {exit_.id: 0 for exit_ in grid.exits}
        self.trace: list[list[int]] = []

        self.planner = RoutePlanner(grid, self._cell_cost)
        self.reroutes = 0

        self.tick = 0
        self.evacuated = 0
        self._quiet_ticks = 0

    def _index(self, x: int, y: int) -> int:
        return y * self.grid.width + x

    def _slow_factor(self, cell) -> float:
        occupied = self.occupancy[self._index(*cell)]
        return max(MIN_SLOW_FACTOR, 1.0 - occupied / self.config.cell_capacity)

    def _cell_cost(self, x: int, y: int) -> float:
        occupied = self.occupancy[self._index(x, y)]
        return 1.0 + OCCUPANCY_COST_WEIGHT * occupied / self.config.cell_capacity

    def _should_reroute(self, agent: Agent) -> bool:
        if not self.config.reroute:
            return False
        if agent.blocked_ticks < REROUTE_AFTER_BLOCKED_TICKS:
            return False
        return self.tick - agent.last_reroute_tick >= REROUTE_COOLDOWN_TICKS

    def _reroute(self, agent: Agent) -> None:
        agent.last_reroute_tick = self.tick
        agent.blocked_ticks = 0

        target = self._best_exit_now(agent)
        path = self.planner.route(agent.position, target, self.tick)

        if not path or len(path) < 2:
            return

        if target != agent.exit_id:
            self.heading_for[agent.exit_id] -= 1
            self.heading_for[target] += 1
        agent.exit_id = target
        agent.path = path
        agent.path_index = 0
        self.reroutes += 1

    def _best_exit_now(self, agent: Agent) -> int:
        current = agent.exit_id
        if len(self.grid.exits) < 2:
            return current

        best_id, best_cost = current, None
        for exit_ in self.grid.exits:
            distance = self.fields[exit_.id].get(agent.position)
            if distance is None:
                continue
            cost = max(distance / self.config.speed,
                       self.heading_for[exit_.id] / exit_.width)
            if exit_.id == current:
                cost -= EXIT_SWITCH_MARGIN_TICKS
            if best_cost is None or cost < best_cost:
                best_id, best_cost = exit_.id, cost
        return best_id

    def active_agents(self) -> list[Agent]:
        return [a for a in self.agents if not a.has_left and not a.is_stranded]

    def run(self) -> SimulationResult:
        stranded = sum(1 for a in self.agents if a.is_stranded)
        evacuable = len(self.agents) - stranded

        self._record_trace()

        if evacuable == 0:
            return self._result("stalled" if stranded else "complete", stranded)

        status = "timeout"
        while self.tick < self.config.max_ticks:
            if self.evacuated >= evacuable:
                status = "complete"
                break

            self.tick += 1
            moved = self.step()
            self._record_tick()

            if moved:
                self._quiet_ticks = 0
            else:
                self._quiet_ticks += 1
                if self._quiet_ticks >= STALL_TICKS:
                    status = "stalled"
                    break
        else:
            if self.evacuated >= evacuable:
                status = "complete"

        return self._result(status, stranded)

    def _vip_clearing_ticks(self) -> int | None:
        ticks = [a.tick_cleared for a in self.agents if a.is_vip and a.tick_cleared]
        return max(ticks) if ticks else None

    def _result(self, status: str, stranded: int) -> SimulationResult:
        return SimulationResult(
            mode=self.config.mode,
            status=status,
            ticks=self.tick,
            agent_count=len(self.agents),
            evacuated=self.evacuated,
            stranded=stranded,
            exit_usage=dict(self.exit_usage),
            exit_ticks=[a.tick_exited for a in self.agents],
            entrance_usage=dict(getattr(self, "entrance_usage", {})),
            checkpoint_usage=dict(getattr(self, "checkpoint_usage", {})),
            vip_count=sum(1 for a in self.agents if a.is_vip),
            vip_clearing_ticks=self._vip_clearing_ticks(),
            stopped_short=getattr(self, "stopped_short", 0),
            reroutes=self.reroutes,
            searches=self.planner.searches,
            trace=self.trace,
            density=self.density.as_dict(),
        )

    def step(self) -> bool:
        admissions = {cell: EXIT_THROUGHPUT_PER_CELL for cell in self.exit_cells}

        order = self.active_agents()
        self.rng.shuffle(order)
        occupants = self._occupants_of(order)
        moved: set = set()

        something_happened = False

        for agent in order:
            if id(agent) in moved:
                continue
            target = agent.next_cell()
            if target is None:
                continue

            agent.credit = min(1.0, agent.credit + agent.speed * self._slow_factor(target))
            if agent.credit < 1.0:
                continue

            if target in self.exit_cells:
                if admissions[target] <= 0:
                    agent.blocked_ticks += 1
                    continue
                admissions[target] -= 1
                self._leave(agent, target)
                something_happened = True
                continue

            if self.occupancy[self._index(*target)] >= self.config.cell_capacity:
                if self._try_swap(agent, target, occupants, moved):
                    something_happened = True
                    continue
                agent.blocked_ticks += 1
                if self._should_reroute(agent):
                    self._reroute(agent)
                continue

            agent.blocked_ticks = 0
            self._move(agent, target)
            something_happened = True

        return something_happened

    def _occupants_of(self, agents: list[Agent]) -> dict:
        by_cell: dict = {}
        for agent in agents:
            by_cell.setdefault(agent.position, []).append(agent)
        return by_cell

    def _try_swap(self, agent: Agent, target, occupants: dict, moved: set) -> bool:
        for other in occupants.get(target, ()):
            if other is agent or id(other) in moved:
                continue
            if other.next_cell() != agent.position:
                continue

            here = agent.position
            agent.x, agent.y = target
            other.x, other.y = here
            agent.path_index += 1
            other.path_index += 1
            agent.credit = max(0.0, agent.credit - 1.0)
            other.credit = max(0.0, other.credit - 1.0)
            agent.blocked_ticks = 0
            other.blocked_ticks = 0
            moved.add(id(agent))
            moved.add(id(other))

            occupants.setdefault(here, []).append(other)
            occupants[target] = [a for a in occupants.get(target, []) if a is not other]
            occupants[here] = [a for a in occupants.get(here, []) if a is not agent]
            occupants.setdefault(target, []).append(agent)
            return True
        return False

    def _move(self, agent: Agent, target) -> None:
        self._set_occupancy(self._index(agent.x, agent.y), -1)
        self._set_occupancy(self._index(*target), 1)
        agent.x, agent.y = target
        agent.path_index += 1
        agent.credit -= 1.0

    def _leave(self, agent: Agent, target) -> None:
        self._set_occupancy(self._index(agent.x, agent.y), -1)
        agent.x, agent.y = target
        agent.credit -= 1.0
        agent.tick_exited = self.tick
        self.evacuated += 1
        if agent.exit_id is not None:
            self.heading_for[agent.exit_id] -= 1

        exit_ = self.grid.exit_for_cell(target)
        if exit_ is not None:
            self.exit_usage[exit_.id] += 1

    def _set_occupancy(self, index: int, delta: int) -> None:
        value = self.occupancy[index] + delta
        self.occupancy[index] = value
        if value:
            self.occupied.add(index)
        else:
            self.occupied.discard(index)

    def _record_tick(self) -> None:
        self._record_trace()
        self.density.record(self.occupancy, list(self.occupied), self.tick)

    def _record_trace(self) -> None:
        positions: list[int] = []
        for agent in self.agents:
            if agent.has_left:
                continue
            positions.append(agent.x)
            positions.append(agent.y)
        self.trace.append(positions)


class ArrivalSimulation(Simulation):
    def __init__(self, grid: Grid, config: SimulationConfig):
        super().__init__(grid, config)

        self.entrance_cells = {cell for door in grid.entrances for cell in door.cells}
        self.entrance_usage = {door.id: 0 for door in grid.entrances}
        self.checkpoint_cells = {c for s_ in grid.checkpoints for c in s_.cells}
        self.checkpoint_usage = {station.id: 0 for station in grid.checkpoints}
        self.arrived = 0
        self._path_cache: dict[tuple, list] = {}

        self.rng = random.Random(config.seed)

        vips = min(config.vip_count, config.num_agents)
        general = config.num_agents - vips

        vip_places = places_in(grid.restricted_spawn_cells, vips,
                               config.cell_capacity, self.rng, "VIP area")
        general_places = places_in(grid.general_spawn_cells, general,
                                   config.cell_capacity, self.rng, "general area")

        self.agents = []
        for index, place in enumerate(vip_places):
            self.agents.append(Agent(id=index, x=-1, y=-1, speed=config.speed,
                                     exit_id=None, target=place, waiting=True,
                                     is_vip=True, cleared=False))
        for offset, place in enumerate(general_places):
            self.agents.append(Agent(id=len(vip_places) + offset, x=-1, y=-1,
                                     speed=config.speed, exit_id=None,
                                     target=place, waiting=True))

        fields = {d.id: distance_field(grid, list(d.cells)) for d in grid.entrances}
        assign_entrances(grid, self.agents, fields)

        self.occupancy = [0] * (grid.width * grid.height)
        self.occupied = set()

        self.stopped_short = 0
        self.claimed: dict = {}
        for agent in self.agents:
            self.claimed[agent.target] = self.claimed.get(agent.target, 0) + 1

        self.queues = {door.id: [] for door in grid.entrances}
        for agent in self.agents:
            if agent.exit_id is not None:
                self.queues[agent.exit_id].append(agent)
        for door_id, queue in self.queues.items():
            reach = fields[door_id]
            queue.sort(key=lambda a: (-reach.get(a.target, 0), a.target[1], a.target[0]))

    def active_agents(self) -> list[Agent]:
        return [a for a in self.agents if a.is_inside and not a.seated]

    def run(self) -> SimulationResult:
        if not self.grid.entrances:
            return self._result("stalled", len(self.agents))

        unreachable = sum(1 for a in self.agents if a.exit_id is None)
        expected = len(self.agents) - unreachable
        self._record_tick()

        if expected == 0:
            return self._result("stalled", unreachable)

        status = "timeout"
        while self.tick < self.config.max_ticks:
            if self.arrived >= expected:
                status = "complete"
                break

            self.tick += 1
            moved = self.step()
            self._record_tick()

            if moved:
                self._quiet_ticks = 0
            else:
                self._quiet_ticks += 1
                if self._quiet_ticks >= STALL_TICKS:
                    status = "stalled"
                    break
        else:
            if self.arrived >= expected:
                status = "complete"

        self.evacuated = self.arrived
        return self._result(status, unreachable)

    def step(self) -> bool:
        something_happened = self._admit()

        clearances = {cell: CHECKPOINT_THROUGHPUT_PER_CELL
                      for cell in self.checkpoint_cells}

        order = self.active_agents()
        self.rng.shuffle(order)
        occupants = self._occupants_of(order)
        moved: set = set()

        for agent in order:
            if id(agent) in moved:
                continue
            target = agent.next_cell()
            if target is None:
                if agent.cleared:
                    self._seat(agent)
                    something_happened = True
                    continue

                station = self._nearest_checkpoint(agent)
                path = astar(self.grid, agent.position, [station]) if station else None
                self.planner.searches += 1
                if path and len(path) > 1:
                    agent.path = path
                    agent.path_index = 0
                    something_happened = True
                continue

            agent.credit = min(1.0, agent.credit + agent.speed * self._slow_factor(target))
            if agent.credit < 1.0:
                continue

            if target in self.checkpoint_cells:
                if clearances.get(target, 0) <= 0:
                    agent.blocked_ticks += 1
                    continue
                if self.occupancy[self._index(*target)] >= self.config.cell_capacity:
                    agent.blocked_ticks += 1
                    continue
                clearances[target] -= 1
                agent.blocked_ticks = 0
                self._move(agent, target)
                self._clear(agent)
                something_happened = True
                if agent.position == agent.target:
                    self._seat(agent)
                continue

            if self.occupancy[self._index(*target)] >= self.config.cell_capacity:
                if self._try_swap(agent, target, occupants, moved):
                    if agent.cleared and agent.position == agent.target:
                        self._seat(agent)
                    something_happened = True
                    continue

                agent.blocked_ticks += 1
                agent.total_blocked += 1

                if not agent.cleared:
                    if self._should_reroute(agent):
                        self._reroute_to_target(agent)
                    continue

                if agent.total_blocked >= GIVE_UP_TICKS:
                    self._stand_here(agent)
                    something_happened = True
                    continue

                if (agent.cleared and target == agent.target
                        and agent.blocked_ticks >= REROUTE_AFTER_BLOCKED_TICKS):
                    self._take_another_place(agent)
                    continue

                if self._should_reroute(agent):
                    if not self._reroute_to_target(agent):
                        self._take_another_place(agent)
                continue

            agent.blocked_ticks = 0
            self._move(agent, target)
            something_happened = True

            if (agent.x, agent.y) == agent.target:
                self._seat(agent)

        return something_happened

    def _admit(self) -> bool:
        if self._queue_inside_is_full():
            return False

        admitted = False
        for door in self.grid.entrances:
            queue = self.queues[door.id]
            for cell in door.cells:
                if not queue:
                    break
                if self.occupancy[self._index(*cell)] >= self.config.cell_capacity:
                    continue

                agent = queue[0]
                path = self._route(cell, agent.target, vip=agent.is_vip)
                if path is None:
                    queue.pop(0)
                    agent.path = []
                    agent.waiting = False
                    continue

                queue.pop(0)
                agent.waiting = False
                agent.x, agent.y = cell
                agent.path = path
                agent.path_index = 0
                self._set_occupancy(self._index(*cell), 1)
                self.entrance_usage[door.id] += 1
                admitted = True

                if (agent.x, agent.y) in self.checkpoint_cells:
                    self._clear(agent)
                if (agent.x, agent.y) == agent.target:
                    self._seat(agent)
        return admitted

    def _queue_inside_is_full(self) -> bool:
        if not self.grid.checkpoints:
            return False
        inside = sum(1 for a in self.agents if a.is_inside and not a.seated)
        return inside >= self.grid.total_checkpoint_width * QUEUE_HOLD_TICKS

    def _off_limits(self, x: int, y: int) -> bool:
        return (x, y) in self.checkpoint_cells or (x, y) in self.grid.restricted_cells

    def _route_cost_for(self, agent: Agent):
        if agent.is_vip:
            return self._cell_cost

        def cost(x: int, y: int) -> float:
            if self._off_limits(x, y):
                return CHECKPOINT_DETOUR_COST
            return self._cell_cost(x, y)

        return cost

    def _route(self, start, target, vip: bool = False):
        key = (start, target, vip)
        if key not in self._path_cache:
            cost = None if vip else self._keep_out
            self._path_cache[key] = astar(self.grid, start, [target], cost=cost)
        return self._path_cache[key]

    def _keep_out(self, x: int, y: int) -> float:
        return CHECKPOINT_DETOUR_COST if self._off_limits(x, y) else 1.0

    def _reroute_to_target(self, agent: Agent) -> bool:
        agent.last_reroute_tick = self.tick
        agent.blocked_ticks = 0
        path = astar(self.grid, agent.position, [agent.target],
                     cost=self._route_cost_for(agent))
        self.planner.searches += 1
        if not path or len(path) < 2:
            return False
        agent.path = path
        agent.path_index = 0
        self.reroutes += 1
        return True

    def _take_another_place(self, agent: Agent) -> bool:
        here = agent.position

        if self.grid.at(*here) == SPAWN:
            self.claimed[agent.target] = max(0, self.claimed.get(agent.target, 1) - 1)
            agent.target = here
            self._seat(agent)
            return True

        reach = distance_field(self.grid, [agent.position])
        candidates = [
            cell for cell in self.grid.spawn_cells
            if cell in reach
            and self.claimed.get(cell, 0) < self.config.cell_capacity
            and self.occupancy[self._index(*cell)] < self.config.cell_capacity
        ]
        if not candidates:
            return False

        candidates.sort(key=lambda c: (reach[c], c[1], c[0]))
        for cell in candidates[:5]:
            path = astar(self.grid, agent.position, [cell],
                         cost=self._route_cost_for(agent))
            self.planner.searches += 1
            if not path:
                continue
            self.claimed[agent.target] = max(0, self.claimed.get(agent.target, 1) - 1)
            self.claimed[cell] = self.claimed.get(cell, 0) + 1
            agent.target = cell
            agent.path = path
            agent.path_index = 0
            self.reroutes += 1
            if agent.position == cell:
                self._seat(agent)
            return True
        return False

    def _clear(self, agent: Agent) -> None:
        if agent.cleared:
            return
        agent.cleared = True
        agent.tick_cleared = self.tick
        station = self.grid.checkpoint_for_cell(agent.position)
        if station is not None:
            self.checkpoint_usage[station.id] += 1
        agent.total_blocked = 0

    def _stand_here(self, agent: Agent) -> None:
        if self.grid.at(*agent.position) != SPAWN:
            self.stopped_short += 1
        self.claimed[agent.target] = max(0, self.claimed.get(agent.target, 1) - 1)
        agent.target = agent.position
        self._seat(agent)

    def _seat(self, agent: Agent) -> None:
        if agent.seated:
            return
        agent.seated = True
        agent.tick_arrived = self.tick
        agent.tick_exited = self.tick
        self.arrived += 1

    def _record_trace(self) -> None:
        positions: list[int] = []
        for agent in self.agents:
            if agent.waiting:
                continue
            if agent.has_left and not agent.seated:
                continue
            positions.append(agent.x)
            positions.append(agent.y)
        self.trace.append(positions)


def simulate(grid: Grid, config: SimulationConfig) -> SimulationResult:
    engine = ArrivalSimulation if config.mode == "arrival" else Simulation
    return engine(grid, config).run()
