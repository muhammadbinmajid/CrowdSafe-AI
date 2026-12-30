from flask import Blueprint, abort, render_template

from .cells import CELL_NAMES, PALETTE_ORDER
from .config import Config
from .db import repository
from .engine.grid import Grid
from .engine.layout import inspect

bp = Blueprint("pages", __name__)

DEFAULT_WIDTH = 30
DEFAULT_HEIGHT = 20


def _palette():
    return [(code, CELL_NAMES[code].capitalize()) for code in PALETTE_ORDER]


@bp.get("/")
def dashboard():
    venues = []
    for summary in repository.list_venues():
        full = repository.get_venue(summary["id"])
        grid = Grid.from_venue(full)
        venues.append({
            **summary,
            "exits": len(grid.exits),
            "exit_width": grid.total_exit_width,
            "entrance_width": grid.total_entrance_width,
            "checkpoints": len(grid.checkpoints),
            "capacity": len(grid.spawn_cells) * Config.CELL_CAPACITY,
            "usable": inspect(grid)["ok"],
        })
    return render_template("dashboard.html", venues=venues)


@bp.get("/editor")
def new_editor():
    venue = {"id": None, "name": "", "width": DEFAULT_WIDTH, "height": DEFAULT_HEIGHT,
             "cells": None}
    return render_template("editor.html", venue=venue, palette=_palette())


@bp.get("/simulate/<int:venue_id>")
def simulate_venue(venue_id: int):
    venue = repository.get_venue(venue_id)
    if venue is None:
        abort(404)
    return render_template("simulate.html", venue=venue)


@bp.get("/compare")
def compare():
    return render_template("compare.html", runs=repository.list_simulations())


@bp.get("/editor/<int:venue_id>")
def edit_venue(venue_id: int):
    venue = repository.get_venue(venue_id)
    if venue is None:
        abort(404)
    return render_template("editor.html", venue=venue, palette=_palette())
