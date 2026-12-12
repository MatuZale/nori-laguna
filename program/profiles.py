"""Passive measurements. No random draws and no history of individual frames."""

from math import cos, pi

DAY = 24.0
GRID = (12, 6)
MAX_GAP = 52
MIN_ALIGNMENT = cos(pi / 4)


def observation():
    return dict(hours=0.0, samples=0, shoal=0.0, together=0.0, with_young=0.0,
                rough=0.0, deep=0.0, sheltered=0.0, cells=0, meals=0, plankton=0, plants=0)


def first_day(identifier, parents):
    return {"ids": [identifier, *parents], "rows": [observation() for _ in range(3)]}


def _cell(fish, width, height):
    x, y = fish["x"], fish["y"]
    if fish.get("tucked") or not (0 <= x < width and 0 <= y < height):
        return 0
    return 1 << (int(x * GRID[0] / width) + GRID[0] * int(y * GRID[1] / height))


def _neighbors(visible):
    aligned = {fish["id"]: set() for fish in visible}
    for i, a in enumerate(visible):
        for b in visible[i + 1:]:
            dx, dy = a["x"] - b["x"], a["y"] - b["y"]
            if dx * dx + dy * dy <= MAX_GAP ** 2 and cos(a["heading"] - b["heading"]) >= MIN_ALIGNMENT:
                aligned[a["id"]].add(b["id"])
                aligned[b["id"]].add(a["id"])
    return aligned


def observe(population, elapsed, surface, width, height, deep_fraction, previous_meals, motion):
    alive = {f["id"]: f for f in population if f["age"] < f["life"] and f["energy"] > 0}
    cells = {key: _cell(f, width, height) for key, f in alive.items()}
    adjacent = _neighbors([f for key, f in alive.items() if cells[key]])
    rough = surface >= .45

    def accumulate(row, fish, hours, child=None):
        key = fish["id"]
        close = adjacent.get(key, ())
        row["hours"] += hours
        row["samples"] += 1
        row["cells"] |= cells[key]
        if cells[key]:
            zones = row.setdefault("zones", [0.0, 0.0, 0.0])
            zones[int(fish["y"] * 3 / height)] += hours
        # Track descents after a calm-to-rough transition. Ignore incomplete or hidden windows.
        if not cells[key]:
            row.pop("onset", None)
        elif rough and row.get("was_rough") is False and "onset" not in row:
            row["onset"] = [motion, fish["y"]]
        row["was_rough"] = rough
        if "onset" in row:
            start, y = row["onset"]
            if motion - start >= 3 - 1e-9:
                row["fronts"] = row.get("fronts", 0) + 1
                row["descents"] = row.get("descents", 0) + int(fish["y"] >= y + .1 * height)
                del row["onset"]
        if fish["action"] == 2 and not fish.get("shelter"):
            row["shoal"] += hours
        if close:
            row["together"] += hours
            if child in close:
                row["with_young"] += hours
        if rough:
            row["rough"] += hours
            if fish["y"] >= height * deep_fraction and not fish.get("tucked"):
                row["deep"] += hours
        if fish.get("tucked"):
            row["sheltered"] += hours
        if fish["meals"] > previous_meals[key]:
            row["meals"] += 1
            source = fish.get("last_bite", {}).get("source")
            if source in ("plankton", "plants"):
                row[source] += 1

    for fish in alive.values():
        if "profile" not in fish:
            fish["profile"] = observation()
        accumulate(fish["profile"], fish, elapsed)
        group = fish.get("first_day")
        if not group:
            continue
        remaining = DAY - group["rows"][0]["hours"]
        if remaining <= 1e-9:
            continue
        for key, row in zip(group["ids"], group["rows"], strict=True):
            if key in alive:
                accumulate(row, alive[key], min(elapsed, remaining), fish["id"])


def summary(row):
    if not row or not row["hours"]:
        return None
    h = row["hours"]
    ratios = {key: round(row[key] / h, 5) for key in ("shoal", "together", "with_young", "sheltered")}
    # These are descriptive labels, never inputs to the neural controller.
    habit = "observing"
    if h >= DAY - 1e-9:
        if ratios["sheltered"] >= .25:
            habit = "shelter"
        elif ratios["together"] >= .65:
            habit = "social"
        elif row["cells"].bit_count() >= 36:
            habit = "explorer"
        elif ratios["together"] <= .25:
            habit = "solitary"
        else:
            habit = "mixed"
    zones = row.get("zones", [])
    return {**ratios, "habit": habit, "hours": round(h, 4), "visited": row["cells"].bit_count(),
            "zones": [round(value / sum(zones), 5) for value in zones] if sum(zones) else None,
            "fronts": row.get("fronts", 0), "descents": row.get("descents", 0),
            "deep": round(row["deep"] / row["rough"], 5) if row["rough"] else None,
            "rough": round(row["rough"], 4),
            **{key: row[key] for key in ("samples", "meals", "plankton", "plants")}}


def view(fish):
    group = fish.get("first_day")
    return {"life": summary(fish.get("profile")),
            "day": [summary(row) for row in group["rows"]] if group else None}
