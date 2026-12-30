from ..cells import SPAWN, WALKABLE
from ..config import Config
from ..engine.density import DENSITY_THRESHOLD
from ..engine.grid import Grid

DISPERSAL_FRACTION = 0.35


def compute(grid: Grid, result, settings: dict, longest_walk: int | None) -> dict:
    walkable = sum(1 for cell in grid.cells if cell in WALKABLE)
    arriving = settings.get("mode") == "arrival"
    doors = grid.entrances if arriving else grid.exits
    usage = result.entrance_usage if arriving else result.exit_usage

    return {
        "mode": settings.get("mode", "evacuation"),
        "crowd": _crowd(result),
        "time": _time(grid, result, settings, longest_walk, doors),
        "congestion": _congestion(grid, result, walkable),
        "exits": _doors(doors, usage, result, settings),
        "trace": {"ticks": len(result.trace)},
    }


def _crowd(result) -> dict:
    return {
        "status": result.status,
        "agents": result.agent_count,
        "evacuated": result.evacuated,
        "stranded": result.stranded,
        "reroutes": result.reroutes,
        "stopped_short": getattr(result, "stopped_short", 0),
    }


def _time(grid: Grid, result, settings: dict, longest_walk: int | None, doors) -> dict:
    clearing = result.clearing_ticks
    walk_floor = (longest_walk or 0) / settings["speed"]
    total_width = sum(door.width for door in doors)
    door_floor = result.agent_count / total_width if total_width else None
    free_flow = max(walk_floor, door_floor) if door_floor else None

    return {
        "clearing_ticks": clearing,
        "clearing_seconds": round(clearing * Config.SECONDS_PER_TICK, 1) if clearing else None,
        "walk_floor_ticks": round(walk_floor, 1),
        "door_floor_ticks": round(door_floor, 1) if door_floor else None,
        "free_flow_ticks": round(free_flow, 1) if free_flow else None,
        "time_ratio": round(clearing / free_flow, 2) if clearing and free_flow else None,
        "binding_constraint": (
            None if not door_floor else ("doors" if door_floor >= walk_floor else "walking")
        ),
    }


def _congestion(grid: Grid, result, walkable: int) -> dict:
    density = result.density
    peak = density["peak_density"]
    above = density["ticks_above_threshold"]
    first = density.get("first_crowded_tick") or [-1] * len(above)
    last = density.get("last_crowded_tick") or [-1] * len(above)
    run_ticks = max(1, len(result.trace) - 1)

    placed = {
        i for i, ticks in enumerate(above)
        if ticks
        and grid.cells[i] == SPAWN
        and 0 <= first[i] <= 1
        and (last[i] - first[i]) <= DISPERSAL_FRACTION * run_ticks
    }

    crowded_indices = [i for i, ticks in enumerate(above) if ticks and i not in placed]
    crowded_cells = len(crowded_indices)
    total_crowded_ticks = sum(above[i] for i in crowded_indices)
    ticks = max(1, len(result.trace) - 1)

    return {
        "threshold": DENSITY_THRESHOLD,
        "peak_density": round(max(peak), 2) if peak else 0.0,
        "crowded_cells": crowded_cells,
        "walkable_cells": walkable,
        "crowded_share": round(crowded_cells / walkable, 4) if walkable else 0.0,
        "longest_crowded_spell": max((above[i] for i in crowded_indices), default=0),
        "placed_dense_cells": len(placed),
        "crowded_intensity": round(total_crowded_ticks / (walkable * ticks), 5) if walkable else 0.0,
    }


def _doors(doorways, usage: dict, result, settings: dict) -> dict:
    total_width = sum(door.width for door in doorways)
    evacuated = max(1, result.evacuated)

    doors = []
    worst_gap = 0.0
    for exit_ in doorways:
        used = usage.get(exit_.id, 0)
        share = used / evacuated
        capacity_share = exit_.width / total_width if total_width else 0
        gap = share - capacity_share
        worst_gap = max(worst_gap, abs(gap))
        doors.append({
            "id": exit_.id,
            "width": exit_.width,
            "used": used,
            "share": round(share, 3),
            "capacity_share": round(capacity_share, 3),
            "overload": round(gap, 3),
        })

    return {
        "total_width": total_width,
        "doors": doors,
        "imbalance": round(worst_gap, 3),
        "people_per_metre": round(result.agent_count / total_width, 1) if total_width else None,
    }
