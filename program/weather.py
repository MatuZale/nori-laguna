"""Station observations, simulated weather and local water motion."""

from math import hypot, sin
from random import Random
from time import time

import stacja


OPTIONS = ("auto", "clear", "cloudy", "rain", "snow", "storm", "station")
CASTLE_CAPACITY = 2
DEEP_FRACTION = 0.67
FOOD_SEED_SALT = 0xA6B8C2


def smooth(value):
    value = max(0.0, min(1.0, value))
    return value * value * (3 - 2 * value)


def _simulated_conditions(mode, settings, now):
    if mode == "clear":
        return mode, 0.0, 0.0
    if mode == "cloudy":
        return mode, 0.56, 0.0
    if mode == "snow":
        return mode, .86, 0.0
    if mode == "rain":
        return mode, .82, .62 * smooth((now - settings["changed"]) / 2.4)
    if mode == "storm":
        rain = smooth((now - settings["changed"]) / 2.4)
        return mode, 0.76 + 0.18 * rain, rain

    period = 86.0
    front, at = divmod(now, period)
    start = 15 + ((settings["seed"] + int(front) * 7919) % 17) / 4
    end = start + 18 + ((settings["seed"] + int(front) * 113) % 11) / 2
    rain = smooth((at - start) / 3.2) * smooth((end - at) / 4.8)
    cloud = max(0.0, 0.54 * sin(now * 0.077 - 0.3))
    cloud = max(cloud, 0.92 * smooth((at - start + 7) / 7) * smooth((end + 8 - at) / 8))
    return ("storm" if rain > 0 else "cloudy" if cloud > 0.18 else "clear"), cloud, rain


def _simulated_sky(mode, settings, motion):
    phase, cloud, rain = _simulated_conditions(mode, settings, motion)
    snow = .82 * smooth((motion - settings["changed"]) / 2.4) if phase == "snow" else 0.0
    return {"phase": phase, "cloud": cloud, "rain": rain, "snow": snow, "surface": max(rain, .24 * snow),
            "thunder": phase == "storm" and rain > .75}


def forcing(settings, motion, wall_clock=None):
    """Keep drawn precipitation separate from the water load sensed by fish."""
    mode = settings["mode"]
    if mode != "station":
        return _simulated_sky(mode, settings, motion)

    timestamp = time() if wall_clock is None else wall_clock
    report = settings.get("observation")
    valid = stacja.fresh(report, timestamp)
    if valid:
        sky = {key: report[key] for key in ("phase", "cloud", "rain", "snow", "ice", "thunder", "surface")}
    else:
        sky = _simulated_sky("auto", settings, motion)
    sky["station"] = {"id": stacja.ICAO, "name": stacja.NAME, "fresh": valid, "at": report["at"] if report else None,
                      "temp": report["temp"] if valid else None, "wind_kt": report["wind_kt"] if valid else None}
    sky["sky_hour"] = stacja.sky_hour(timestamp)
    return sky


def turbulence(x, y, now, rain, height, castle, *, tucked=False):
    if not rain or tucked:
        return 0.0
    surface = max(0.0, 1 - y / height)
    gust = 0.79 + 0.21 * sin(x * 0.021 - now * 2.2)
    lee = 1 - 0.42 * max(0.0, 1 - hypot(x - castle[0], y - castle[1]) / 78)
    return rain * (0.12 + 0.88 * surface ** 1.65) * gust * lee


def food_random(seed, ordinal):
    return Random((seed & 0xFFFFFFFF) ^ (ordinal * FOOD_SEED_SALT)).random
