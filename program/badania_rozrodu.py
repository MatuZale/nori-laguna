"""Sprawdza, czy stado startujące od założycieli utrzymuje się z rozrodu."""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
import json
from statistics import median

from akwarium import DEMO_START, STEP
from model import Aquarium, DEMO_DAY_SECONDS, MAX_TARGET, MIN_TARGET

SEEDS = (334, 721, 1729, 512, 54027, 12711, 101, 8192, 20261205, 98761)


def simulate(job):
    seed, days, target, mutation = job
    tank = Aquarium("demo", seed, DEMO_START)
    tank.configure({**tank.settings, "target": target, "mutation": mutation})
    tank.events.clear()
    guests = {tank.data["visitor"]["fish_id"]}
    residents_at_start = len(tank.fish) - len(guests)
    minimum, maximum = residents_at_start, residents_at_start
    first_extinction = None
    births, deaths = Counter(), Counter()
    daily = []
    steps = round(DEMO_DAY_SECONDS / STEP)
    for day in range(1, days + 1):
        for _ in range(steps):
            tank.advance(STEP)
            guest_id = tank.data["visitor"]["fish_id"]
            population = len(tank.fish) - int(guest_id is not None)
            minimum, maximum = min(minimum, population), max(maximum, population)
            if len(tank.fish) > tank.bounds[1]:
                raise AssertionError((seed, day, "Przekroczono limit populacji"))
            if not population and first_extinction is None:
                first_extinction = day
            for kind, event in tank.events:
                if kind == "birth" and event["id"] == guest_id:
                    guests.add(guest_id)
                    births["matuzale"] += 1
                elif kind == "birth":
                    parents = set(event["parents"])
                    residents = {fish["id"] for fish in tank.fish} - guests
                    if event["source"] != "pair" or len(parents) != 2 or not parents <= residents:
                        raise AssertionError((seed, day, "Narodziny bez dwojga żyjących mieszkańców", event))
                    births["z_par"] += 1
                elif kind == "death" and event["id"] not in guests:
                    deaths[event["cause"]] += 1
            tank.events.clear()
        if residents_at_start + births["z_par"] - sum(deaths.values()) != population:
            raise AssertionError((seed, day, "Bilans liczebności się nie zgadza"))
        daily.append(population)
    generation = max((fish["generation"] for fish in tank.fish if fish["id"] not in guests),
                     default=None)
    return {
        "ziarno": seed, "mieszkancy_na_starcie": residents_at_start, "mieszkancy_na_koncu": daily[-1],
        "zakres_mieszkancow": [minimum, maximum], "mediana_ostatnich_30_dob": median(daily[-30:]),
        "zakres_po_pierwszym_tygodniu": [min(daily[7:]), max(daily[7:])] if days > 7 else None,
        "doba_wymarcia": first_extinction, "narodziny_z_par": births["z_par"],
        "nastepcy_matuzale": births["matuzale"], "zgony_mieszkancow": dict(deaths),
        "zyjace_pokolenie": generation,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dni", type=int, default=365)
    parser.add_argument("--ziarna", type=int, nargs="+", default=SEEDS)
    parser.add_argument("--procesy", type=int, default=4)
    parser.add_argument("--cel", type=int, default=18, choices=range(MIN_TARGET, MAX_TARGET + 1),
                        metavar="8–32")
    parser.add_argument("--mutacja", type=int, default=20, choices=range(51), metavar="0–50")
    args = parser.parse_args()
    if args.dni < 1 or args.procesy < 1:
        parser.error("Liczba dób i procesów musi być dodatnia.")
    jobs = [(seed, args.dni, args.cel, args.mutacja) for seed in args.ziarna]
    with ProcessPoolExecutor(max_workers=args.procesy) as pool:
        results = list(pool.map(simulate, jobs))
    print(json.dumps({"doby": args.dni, "sekundy_ruchu_na_dobe": DEMO_DAY_SECONDS,
                      "cel": args.cel, "mutacja": args.mutacja, "przebiegi": results},
                     ensure_ascii=False, indent=2))
    return int(any(row["doba_wymarcia"] is not None for row in results))


if __name__ == "__main__":
    raise SystemExit(main())
