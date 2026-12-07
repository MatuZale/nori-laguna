"""Short-lived sensory responses and rhythms in the weather aquarium."""

from math import cos, hypot, sin


# The upper battlements of the two outer towers, in aquarium coordinates.
PERCHES = ((281, 218), (464, 218))
BUBBLE_COLUMN = 681
OBSERVATION_LABELS = {"bubbles": "Obserwuje bąbelki", "sign": "Bada światło",
                      "gull": "Obserwuje mewę", "shark": "Obserwuje Matuzale"}


def fraction(value):
    return max(0.0, min(1.0, value))


def fatigue(fish):
    return fish.get("fatigue", .24 + .22 * (1 + sin(fish["phase"])))


def satiety(fish):
    return fraction((fish["energy"] - .42) / .55)


def startle(fish, now):
    return fraction(1 - (now - fish.get("spooked_at", -1e6)) / 1.25)


def sense_startle(fish, now, neighbor, shark, shark_signal, turbulence):
    x, y = fish["x"], fish["y"]
    # A nearby fish can startle its neighbor when it arrives fast and head on.
    neighbor_signal = 0.0
    if neighbor is not None and neighbor["speed"] > 65:
        dx, dy = x - neighbor["x"], y - neighbor["y"]
        gap = hypot(dx, dy)
        toward = (dx * cos(neighbor["heading"]) + dy * sin(neighbor["heading"])) / max(1, gap)
        neighbor_signal = fraction(1 - gap / 52) * fraction((neighbor["speed"] - 65) / 42) * fraction(toward)
    cue, source = max((shark_signal, shark), (turbulence * .9, None), (neighbor_signal, neighbor),
                      key=lambda pair: pair[0])
    expected = fish.get("alarm_cue", 0.0)
    jump = cue - expected
    fish["alarm_cue"] = expected + (.29 if jump > 0 else .44) * jump
    if cue > .31 and jump > .16 and now - fish.get("spooked_at", -1e6) > 3.8:
        fish["spooked_at"] = now
        fish["spooked_from"] = [source["x"], source["y"]] if source is not None else [x, 0]
    return startle(fish, now)


def excitement(fish, now):
    bite = fish.get("last_bite")
    if bite is None:
        return 0.0
    elapsed = now - bite["at"]
    return satiety(fish) * fraction((elapsed - .32) / .30) * fraction((2.35 - elapsed) / .62)


def focus(fish, now, sign, sign_spot, gull, gull_x, shark, sight, shark_signal):
    x, y = fish["x"], fish["y"]
    curiosity = fish["traits"]["curiosity"]
    bubble_y = min(247, max(72, y * .72 + 33))
    bubble_gap = hypot(x - BUBBLE_COLUMN, y - bubble_y)
    bubbles = .83 * curiosity * fraction(1 - bubble_gap / 144) * (.66 + .34 * sin(now * .47) ** 2)
    watching_shark = 1.05 * curiosity * sight * (1 - shark_signal) ** 2
    return max((bubbles, "bubbles", (BUBBLE_COLUMN, bubble_y)), (sign, "sign", sign_spot),
               (gull, "gull", (gull_x, 49)), (watching_shark, "shark", (shark["x"], shark["y"]) if shark else (x, y)),
               key=lambda target: target[0])


def current(x, y, now, surface):
    return ((2.3 + 5.2 * surface) * sin(y * .031 + now * .57),
            (1.3 + 2.8 * surface) * sin(x * .044 - now * .52))
