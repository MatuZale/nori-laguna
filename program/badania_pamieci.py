"""Próba przeniesienia karmnika. Wynik JSON wypisywany jest na stdout."""

import argparse
from copy import deepcopy
import json
from math import pi
from statistics import mean

from akwarium import DEMO_START, STEP
from model import Aquarium, FEED_STATIONS, HEIGHT, WIDTH
from network import preferred_place


SEEDS = (334, 721, 1729, 512, 54027, 12711)
STATIONS = (FEED_STATIONS["left"], FEED_STATIONS["right"])
HEADINGS = (0.0, pi / 2, pi, 3 * pi / 2)
OFFSETS = ((4, 5), (-8, -7), (5, -2), (0, 4))
LIMIT = 8.0


def isolate(seed, founder):
    tank = Aquarium("live", seed, DEMO_START)
    tank.data["fish"] = [tank.fish[founder]]
    tank.data["visitor"]["fish_id"] = None
    tank.data["visitor"]["next"] = 1e9
    return tank


def advance(tank):
    tank.advance(STEP, tank.data["clock"] + STEP)


def pose(tank, x, y, heading):
    fish = tank.fish[0]
    fish.update(x=x, y=y, energy=0.28, action=0, direction=heading, heading=heading,
                speed=38.0, fear=0.0, hiding=False, recalling=False)
    for transient in ("place_search", "food_memory", "last_shark"):
        fish.pop(transient, None)
    network = fish["network"]
    network["activity"] = [0.26, 0.02, 0.10] + [0.0] * (len(network["nodes"]) - 3)
    network["trace"] = [0.0] * len(network["links"])
    tank.data["think_after"] = tank.data["motion"]
    return fish


def place_pellet(tank, x, y):
    tank.data["food"] = [{"x": x, "y": y, "until": tank.data["hours"] + 6.5}]


def experience(tank, station):
    # Standardised encounters deliver the same number of real meals in each arm.
    x, y = STATIONS[station]
    for dx, dy in OFFSETS:
        heading = 0.0 if station == 1 else pi
        # Start facing the pellet; each mouthful must pass through the swimming code.
        fish = pose(tank, x + dx + (17 if station == 0 else -17), y + dy, heading)
        meals = fish["meals"]
        place_pellet(tank, x + dx, y + dy)
        for _ in range(30):
            advance(tank)
            if fish["meals"] > meals:
                break
        assert fish["meals"] == meals + 1


def probe(tank, station, heading, recall):
    trial = Aquarium("live", 0, DEMO_START, saved=deepcopy(tank.data),
                     learning="fixed", learn_places=recall)
    fish = pose(trial, WIDTH / 2, HEIGHT / 2, heading)
    place_pellet(trial, *STATIONS[station])
    assert trial._nearest(fish, trial.data["food"], 225)[0] is None
    side = None
    for tick in range(round(LIMIT / STEP)):
        advance(trial)
        dx = fish["x"] - WIDTH / 2
        if side is None and abs(dx) >= 40:
            side = int(dx > 0)
            # Even a straight horizontal trajectory cannot see food at this threshold.
            assert trial._nearest(fish, trial.data["food"], 225)[0] is None
        if not trial.data["food"]:
            return side == station, True, (tick + 1) * STEP
    return side == station, False, LIMIT


def omission(tank):
    fish = pose(tank, WIDTH / 2, HEIGHT / 2, pi / 2)
    tank.data["food"] = []
    memory = fish["network"]["place_memory"]
    index = preferred_place(memory)
    before = memory["weights"][index]
    for _ in range(140):
        advance(tank)
        if memory["weights"][index] < before:
            return True
    return False


def experiment(seed):
    results = []
    for founder in range(3):
        for first in (0, 1):
            tank = isolate(seed, founder)
            for stage, station in (("pierwsze_miejsce", first), ("po_przeniesieniu", 1 - first)):
                unreinforced = omission(tank) if stage == "po_przeniesieniu" else False
                experience(tank, station)
                # Test the long-term association once the short refractory period has expired.
                # No simulation step or extra learning happens during this experimental interval.
                tank.data["hours"] += 7
                for recall in (False, True):
                    trials = [probe(tank, station, direction, recall) for direction in HEADINGS]
                    results.append({"faza": stage, "odczyt_pamieci": recall, "ryba": tank.fish[0]["name"],
                                    "pierwsza_stacja": first, "wygaszenie": unreinforced,
                                    "wybor_przed_zobaczeniem": sum(row[0] for row in trials),
                                    "zjedzone": sum(row[1] for row in trials),
                                    "czas_z_limitem": sum(row[2] for row in trials), "n": len(trials)})
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ziarna", type=int, nargs="+", default=SEEDS)
    args = parser.parse_args()
    rows = [dict(seed=seed, **row) for seed in args.ziarna for row in experiment(seed)]
    summary = []
    for stage in ("pierwsze_miejsce", "po_przeniesieniu"):
        for recall in (False, True):
            group = [r for r in rows if r["faza"] == stage and r["odczyt_pamieci"] == recall]
            n = sum(r["n"] for r in group)
            summary.append({"faza": stage, "odczyt_pamieci": recall, "proby": n,
                            "wybor_przed_zobaczeniem": sum(r["wybor_przed_zobaczeniem"] for r in group),
                            "zjedzone": sum(r["zjedzone"] for r in group),
                            "sredni_czas_z_limitem_s": round(sum(r["czas_z_limitem"] for r in group) / n, 3),
                            "udzial_trafien_na_ziarno": [round(mean(r["wybor_przed_zobaczeniem"] / r["n"]
                                for r in group if r["seed"] == seed), 3) for seed in args.ziarna]})
    print(json.dumps({"ziarna": args.ziarna, "stacje": STATIONS, "limit_s": LIMIT,
                      "procedura": "Trzy ryby domowe, dwa lustrzane przypisania karmnika, cztery kierunki startowe. "
                      "Cztery rzeczywiście zjedzone porcje na stację, jedna nieudana wizyta przed zmianą. "
                      "Próby na kopiach tej samej ryby z zamrożonym uczeniem. Warunek kontrolny wyłącza sam odczyt miejsc. "
                      "Wybór strony mierzymy przed wejściem w zasięg wzroku. Próby tej samej ryby są powiązane.",
                      "udane_wygaszenia": sum(r["wygaszenie"] for r in rows if r["odczyt_pamieci"]),
                      "podsumowanie": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
