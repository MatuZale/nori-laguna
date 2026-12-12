"""Light-limited food patches and plant cover in the optional living lagoon."""

from math import cos, hypot, pi, sin

SEASONS = ("winter", "spring", "summer", "autumn")
SUPPLIES = ("steady", "scarce", "abundant", "seasonal")
SEASON_DAYS = 5
CAPACITY = {"plankton": 3, "plants": 4}
# Patches are in the same 720 x 330 coordinate system as the fish.
ROOTS = ((53, 284), (164, 295), (557, 289), (656, 275))
COLONIES = ((105, 78), (230, 122), (347, 65), (492, 115), (590, 72))


def season_index(mode, hours, local):
    if mode == "demo":
        return int((hours + 1e-8) // (24 * SEASON_DAYS)) % 4
    return (local.month % 12) // 3


def ration_factor(supply, season):
    if supply == "seasonal":
        return (.45, .90, 1.30, .75)[season]
    return {"steady": 1.0, "scarce": .5, "abundant": 1.5}[supply]


def initialize():
    patches = [{"source": kind, "x": x, "y": y, "stock": 1.0}
               for kind, centers in (("plants", ROOTS), ("plankton", COLONIES))
               for x, y in centers]
    return {"patches": patches, "eaten": {"plants": 0, "plankton": 0}}


def advance(state, hours, motion, season, sky_hour, cloud):
    light = max(0, sin((sky_hour - 6) * pi / 12)) * (1 - .75 * cloud)
    temperature = (15, 19, 24, 18)[season] + 2.0 * light - .75 * cos(sky_hour * pi / 12)
    state.update(season=SEASONS[season], temperature=temperature, light=light,
                 metabolism=2 ** ((temperature - 20) / 12))
    colonies = state["patches"][len(ROOTS):]
    for i, patch in enumerate(colonies):
        x, y = COLONIES[i]
        patch["x"] = x + 37 * sin(.09 * motion + i * 1.47)
        patch["y"] = y + 22 * cos(.07 * motion + i)
    for patch in state["patches"]:
        kind = patch["source"]
        rate = .36 if kind == "plankton" else .18
        patch["stock"] = min(CAPACITY[kind], patch["stock"] + hours * rate * light * state["metabolism"])


def cover(x, y):
    if y < 207:
        return 0.0
    return max(0.0, 1 - min(hypot(x - u, y - v) for u, v in ROOTS) / 65)


def available(state):
    return [patch for patch in state["patches"] if patch["stock"] >= 1]


def graze(state, x, y):
    # All fish share the same stock. A patch eaten this step can run out before the next fish arrives.
    for patch in state["patches"]:
        if patch["stock"] >= 1 and (patch["x"] - x) ** 2 + (patch["y"] - y) ** 2 < 169:
            patch["stock"] -= 1
            state["eaten"][patch["source"]] += 1
            return patch
    return None


def view(state):
    return {"season": state["season"], "temperature": round(state["temperature"], 1),
            "metabolism": round(state["metabolism"], 3), "light": round(state["light"], 3),
            "eaten": dict(state["eaten"]),
            "patches": [[p["source"], round(p["x"], 1), round(p["y"], 1), int(p["stock"])]
                        for p in state["patches"]]}
