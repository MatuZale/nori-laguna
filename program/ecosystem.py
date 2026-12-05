"""Rare visits and spatial cover for the aquarium."""

from math import exp, hypot, pi, sin


COVER = ((94, 273), (361, 296), (581, 269))
SIGN_LIGHT = (183, 291)
SIGN_LOOKOUT = (183, 260)
DEATH_CAUSES = {"age": "starość", "hunger": "głód", "exhaustion": "wyczerpanie przy rekinie"}


def night(hour):
    return hour >= 22 or hour < 7


def gulls(motion, mode, hour, width):
    if not 6 <= hour < 20:
        return []
    first, period, duration = (52, 181, 7.4) if mode == "live" else (8, 41, 5.2)
    elapsed = motion - first
    if elapsed < 0:
        return []
    trip = int(elapsed / period)
    passed = elapsed - trip * period - (trip * 13 % 19)
    direction = 1 if trip % 2 == 0 else -1
    birds = []
    for follower in range(2 if trip % 3 == 1 else 1):
        phase = (passed - follower * .82) / duration
        if 0 <= phase <= 1:
            x = -24 + (width + 48) * phase
            y = 12 + follower * 6 + 2.4 * sin(phase * 2 * pi + trip)
            birds.append((x if direction > 0 else width - x, y, passed * 11 + follower * 1.8, direction))
    return birds


def novelty(fish, hours):
    memory = fish.get("sign_memory")
    if memory is None:
        return 1.0
    return 1.0 - memory["familiarity"] * exp(-max(0.0, hours - memory["last"]) / 28.0)


def sense_sign(fish, hours, illuminated, appetite, fear, plastic):
    memory = fish.get("sign_memory")
    if not illuminated:
        if memory is not None:
            memory["inside"] = False
        return 0.0
    x, y = fish["x"], fish["y"]
    distance = hypot(x - SIGN_LIGHT[0], y - SIGN_LIGHT[1])
    if memory is not None and memory["inside"] and hypot(x - SIGN_LOOKOUT[0], y - SIGN_LOOKOUT[1]) > 52:
        memory["inside"] = False
    if distance >= 152:
        return 0.0
    response = novelty(fish, hours)
    if hypot(x - SIGN_LOOKOUT[0], y - SIGN_LOOKOUT[1]) < 24 and not (memory and memory["inside"]):
        if memory is None:
            fish["sign_memory"] = memory = {"visits": 0, "familiarity": 0.0, "last": hours}
        memory["inside"] = True
        memory["visits"] += 1
        # Short-term depression of the light-to-exploration input after a real encounter.
        if plastic:
            response *= 0.39
            memory.update(familiarity=1.0 - response, last=hours)
    return ((1.0 - distance / 152) * response * fish["traits"]["curiosity"]
            * (1.0 - 0.87 * appetite) * (1.0 - fear))


def draw_number(visitor):
    visitor["rng"] = (1664525 * visitor["rng"] + 1013904223) & 0xFFFFFFFF
    return visitor["rng"] / 4294967296


def schedule(visitor, now, mode, first=False):
    low, high = (3600, 7200) if mode == "live" else ((8, 12) if first else (24, 40))
    visitor["next"] = now + low + (high - low) * draw_number(visitor)


def new_visitor(seed, identifier, now, mode):
    visitor = {"fish_id": identifier, "rng": (seed ^ 0x71A53B29) & 0xFFFFFFFF,
               "current": None, "last": None, "count": 0}
    schedule(visitor, now, mode, first=True)
    return visitor


def start(visitor, now, mode, timestamp, preferred_y):
    visitor["count"] += 1
    visitor["current"] = {
        "id": visitor["count"], "start": now, "at": timestamp,
        "duration": 20.0 if mode == "live" else 10.0,
        "direction": 1 if draw_number(visitor) < 0.5 else -1,
        "lane": min(234, max(95, preferred_y + (draw_number(visitor) - 0.5) * 48)),
        "steer": 0.0, "responses": {},
    }


def place(visitor, fish, now, width, seconds):
    current = visitor["current"]
    progress = min(1.0, max(0.0, (now - current["start"]) / current["duration"]))
    forward = current["direction"] > 0
    x = -82 + (width + 164) * progress
    fish["x"] = x if forward else width - x
    steering = sin(fish["direction"]) * 24 if fish["action"] == 1 else 0.0
    current["steer"] = min(33.0, max(-33.0, current["steer"] * (1 - 0.42 * seconds) + steering * seconds))
    fish["y"] = current["lane"] + 19 * sin(progress * 2 * pi) + current["steer"]
    fish["heading"] = 0.0 if forward else pi
    fish["speed"] = (width + 164) / current["duration"]
    return progress >= 1.0


def expose(visitor, fish, *, fled=False, ate=False, hid=False):
    current = visitor["current"]
    if current is None:
        return
    history = current["responses"].setdefault(str(fish["id"]), {"fled": False, "ate": False, "hid": False})
    history["fled"] |= fled
    history["ate"] |= ate
    history["hid"] |= hid


def summary(current):
    reports = current["responses"].values()
    return {
        "id": current["id"], "at": current["at"], "seen": len(current["responses"]),
        "fled": sum(row["fled"] for row in reports),
        "ate": sum(row["ate"] for row in reports),
        "hid": sum(row["hid"] for row in reports),
    }


def finish(visitor, now, mode):
    current = visitor["current"]
    if current is None:
        return None
    record = summary(current)
    record["elapsed"] = round(now - current["start"], 2)
    record["responses"] = current["responses"]
    visitor["current"] = None
    visitor["last"] = record
    schedule(visitor, now, mode)
    return record


def cover_distance(x, y):
    anchor = min(COVER, key=lambda point: (point[0] - x) ** 2 + (point[1] - y) ** 2)
    return anchor, hypot(anchor[0] - x, anchor[1] - y)
