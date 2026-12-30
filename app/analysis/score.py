TIME_WEIGHT = 35
CONGESTION_WEIGHT = 40
EXIT_WEIGHT = 25

COMFORTABLE_SECONDS = 45
ALARMING_SECONDS = 180

HEAVY_CROWDED_SHARE = 0.35
HEAVY_INTENSITY = 0.12

COMFORTABLE_DOOR_TICKS = 40
ALARMING_DOOR_TICKS = 150

GRADES = ((85, "A"), (70, "B"), (55, "C"), (40, "D"))

STRANDED_CEILING = 35


def _ramp(value, good, bad, weight):
    if value is None:
        return 0.0
    if bad == good:
        return 0.0
    fraction = (value - good) / (bad - good)
    return max(0.0, min(1.0, fraction)) * weight


def score(metrics: dict) -> dict:
    penalties = [
        _time_penalty(metrics["time"]),
        _congestion_penalty(metrics["congestion"]),
        _exit_penalty(metrics["exits"], metrics["time"]),
    ]

    total = round(max(0.0, 100 - sum(p["penalty"] for p in penalties)))
    caps = []

    crowd = metrics["crowd"]
    if crowd["stranded"]:
        total = min(total, STRANDED_CEILING)
        caps.append(f"{crowd['stranded']} people had no route to an exit")
    elif crowd["status"] != "complete":
        total = min(total, STRANDED_CEILING)
        caps.append("the venue did not clear within the time limit")

    return {
        "score": total,
        "grade": _grade(total),
        "components": penalties,
        "capped_by": caps,
    }


def _grade(total: int) -> str:
    for threshold, letter in GRADES:
        if total >= threshold:
            return letter
    return "F"


def _time_penalty(time: dict) -> dict:
    seconds = time["clearing_seconds"]
    ratio = time["time_ratio"]
    penalty = _ramp(seconds, COMFORTABLE_SECONDS, ALARMING_SECONDS, TIME_WEIGHT)

    if penalty < 1:
        detail = f"Clears in {seconds:.0f} s." if seconds else "Cleared quickly."
    else:
        detail = f"Takes {seconds:.0f} s to clear"
        if ratio:
            detail += f", {ratio}x what an unobstructed evacuation would need"
        detail += "."

    return {
        "name": "Time",
        "penalty": round(penalty, 1),
        "weight": TIME_WEIGHT,
        "detail": detail,
    }


def _congestion_penalty(congestion: dict) -> dict:
    half = CONGESTION_WEIGHT / 2
    extent = _ramp(congestion["crowded_share"], 0.0, HEAVY_CROWDED_SHARE, half)
    persistence = _ramp(congestion["crowded_intensity"], 0.0, HEAVY_INTENSITY, half)
    penalty = extent + persistence

    cells = congestion["crowded_cells"]
    if not cells:
        detail = f"Never exceeded {congestion['threshold']} people per m²."
    else:
        share = congestion["crowded_share"] * 100
        detail = (
            f"{cells} cells ({share:.0f}% of the floor) went over "
            f"{congestion['threshold']} people per m², the worst for "
            f"{congestion['longest_crowded_spell']} ticks."
        )

    return {
        "name": "Congestion",
        "penalty": round(penalty, 1),
        "weight": CONGESTION_WEIGHT,
        "detail": detail,
    }


def _exit_penalty(exits: dict, time: dict) -> dict:
    capacity_share = EXIT_WEIGHT * 0.6
    balance_share = EXIT_WEIGHT * 0.4

    capacity = _ramp(time["door_floor_ticks"], COMFORTABLE_DOOR_TICKS,
                     ALARMING_DOOR_TICKS, capacity_share)

    pressure = min(1.0, (time["door_floor_ticks"] or 0) / COMFORTABLE_DOOR_TICKS)
    balance = _ramp(exits["imbalance"], 0.1, 0.5, balance_share) * pressure
    penalty = capacity + balance

    worst = max(exits["doors"], key=lambda d: d["overload"], default=None)
    if capacity >= balance and capacity > 1:
        detail = (
            f"{exits['total_width']} m of exit for {exits['people_per_metre']:.0f} "
            "people per metre."
        )
    elif worst and balance > 1:
        detail = (
            f"Exit {worst['id']} took {worst['share'] * 100:.0f}% of the crowd "
            f"on {worst['capacity_share'] * 100:.0f}% of the exit width."
        )
    else:
        detail = "Exits are wide enough and evenly used."

    return {
        "name": "Exits",
        "penalty": round(penalty, 1),
        "weight": EXIT_WEIGHT,
        "detail": detail,
    }
