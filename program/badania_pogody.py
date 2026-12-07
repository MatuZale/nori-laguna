#!/usr/bin/env python3
"""Paired storm and calm runs with matched founders and food schedules."""

import argparse
import json
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from statistics import mean

from akwarium import DEMO_START, STEP
from model import Aquarium, DEMO_DAY_SECONDS, HEIGHT, WIDTH
from network import HIDE, learned_edges
from weather import CASTLE_CAPACITY, DEEP_FRACTION, food_random, forcing


def observe(tank, counts, previous_inside):
    agents = tank.fish
    inside = {fish["id"] for fish in agents if fish.get("tucked")}
    counts["samples"] += 1
    counts["fish_steps"] += len(agents)
    counts["depth_sum"] += sum(fish["y"] / HEIGHT for fish in agents)
    counts["deep"] += sum(fish["y"] >= HEIGHT * DEEP_FRACTION and fish["id"] not in inside for fish in agents)
    counts["inside"] += len(inside)
    counts["entries"] += len(inside - previous_inside)
    counts["diving"] += sum(fish["action"] == 3 for fish in agents)
    counts["seeking"] += sum(fish["action"] == 4 and fish["id"] not in inside for fish in agents)
    counts["energy_sum"] += sum(fish["energy"] for fish in agents)
    return inside


def run(job):
    seed, days, learning, storms = job
    tank = Aquarium("demo", seed, DEMO_START, weather_demo=True, learning=learning)
    schedule = dict(tank.data["weather"])
    if not storms:
        tank.set_weather("clear")
    window = Counter()
    counts = Counter()
    last_inside = set()
    steps = round(days * DEMO_DAY_SECONDS / STEP)
    population = []
    for step in range(steps):
        before = {fish["id"]: (fish.get("weather_work", 0.0), fish["meals"]) for fish in tank.fish}
        tank.advance(STEP)
        now = tank.data["motion"]
        # Sample the same time windows in calm controls as on days with rain.
        measured = forcing(schedule, now)["surface"] >= 0.45
        if measured:
            last_inside = observe(tank, window, last_inside)
            for fish in tank.fish:
                previous_work, previous_meals = before.get(fish["id"], (0, 0))
                window["work_delta"] += fish.get("weather_work", 0.0) - previous_work
                window["meals"] += fish["meals"] - previous_meals
        else:
            last_inside = {fish["id"] for fish in tank.fish if fish.get("tucked")}
        if len(last_inside) > CASTLE_CAPACITY:
            raise AssertionError("Przekroczona pojemność zamku")
        for kind, record in tank.events:
            if kind == "birth" and record["source"] == "pair":
                if HIDE not in record["network"]["nodes"]:
                    raise AssertionError("Potomek utracił wyjście sieci do zamku")
                counts["pairs"] += 1
                if "synapse" in record["mutations"]:
                    counts["weight_mutations"] += 1
            if kind == "feed":
                counts["food"] += record["portions"]
            if kind == "death" and measured:
                previous_work, previous_meals = before[record["id"]]
                window["work_delta"] += record["weather_work"] - previous_work
                window["meals"] += record["meals"] - previous_meals
        tank.events.clear()
        if (step + 1) % round(DEMO_DAY_SECONDS / STEP) == 0:
            population.append(len(tank.fish))
    learned = sum(learned_edges(fish["network"]) for fish in tank.fish)
    if learning == "fixed" and learned:
        raise AssertionError("Zmiana wag za życia w próbie z zamrożonymi wagami")
    n = window["fish_steps"]
    return {"seed": seed, "learning": learning, "storms": storms,
            "window_fish_steps": n, "window_samples": window["samples"],
            "depth_pct": 100 * window["depth_sum"] / n if n else None,
            "deep_pct": 100 * window["deep"] / n if n else None,
            "inside_pct": 100 * window["inside"] / n if n else None,
            "dive_pct": 100 * window["diving"] / n if n else None,
            "seeking_pct": 100 * window["seeking"] / n if n else None,
            "castle_entries": window["entries"],
            "energy_pct": 100 * window["energy_sum"] / n if n else None,
            "storm_work_per_fish_second": window["work_delta"] / (n * STEP) if n else None,
            "meal_rate_per_fish_minute": 60 * window["meals"] / (n * STEP) if n else None,
            "population_min": min(population), "population_end": population[-1],
            "births": counts["pairs"], "mutations_weights": counts["weight_mutations"],
            "mutations_structure": tank.data["network_growths"], "inherited_learning": tank.data["inherited_learning"],
            "learned_edges_alive": learned, "max_generation": max(map(int, tank.data["cohorts"])),
            "deaths": tank.data["death_causes"], "food_supplied": counts["food"]}


METRICS = ("depth_pct", "deep_pct", "inside_pct", "castle_entries", "energy_pct", "storm_work_per_fish_second",
           "meal_rate_per_fish_minute", "population_end", "births", "mutations_weights", "mutations_structure")


def summarize(results):
    return {key: round(mean(row[key] for row in results if row[key] is not None), 6)
            if any(row[key] is not None for row in results) else None for key in METRICS}


def paired_results(results):
    by_seed = {(row["seed"], row["learning"], row["storms"]): row for row in results}
    pairs = []
    for seed, learning, storms in by_seed:
        if learning != "dynamic" or not storms:
            continue
        dynamic = by_seed[seed, "dynamic", True]
        fixed = by_seed[seed, "fixed", True]
        pair = {"seed": seed}
        for key in METRICS:
            if dynamic[key] is not None and fixed[key] is not None:
                pair[key] = dynamic[key] - fixed[key]
        pairs.append(pair)
    return pairs


def episode(seed, scenario, learning, weights=None, *, storm=True):
    # Reset all physical states and memory. Only the trained synaptic weights cross episodes.
    tank = Aquarium("demo", seed, DEMO_START, weather_demo=True, learning=learning, learn_places=False)
    tank.data["pair_after"] = 1e6
    tank.set_weather("storm" if storm else "clear")
    random = food_random(seed, 100000 + scenario)
    for fish in tank.fish:
        fish["x"] = WIDTH * (0.13 + 0.74 * random())
        fish["y"] = HEIGHT * (0.23 + 0.62 * random())
        if weights is not None:
            for edge, weight in zip(fish["network"]["links"], weights[fish["id"]], strict=True):
                edge[2] = weight
    window = Counter()
    previous_inside = set()
    for step in range(round(14 / STEP)):
        tank.advance(STEP)
        if step >= round(2.4 / STEP):
            previous_inside = observe(tank, window, previous_inside)
    if len(tank.fish) != 8:
        raise AssertionError("W krótkiej próbie muszą pozostać wszystkie ryby założycielskie")
    results = {"depth_pct": 100 * window["depth_sum"] / window["fish_steps"],
               "deep_pct": 100 * window["deep"] / window["fish_steps"], "castle_entries": window["entries"],
               "storm_work": mean(fish.get("weather_work", 0.0) for fish in tank.fish),
               "end_energy": mean(fish["energy"] for fish in tank.fish),
               "meals": sum(fish["meals"] for fish in tank.fish),
               "learned_edges": sum(learned_edges(fish["network"]) for fish in tank.fish)}
    weights = {fish["id"]: [edge[2] for edge in fish["network"]["links"]] for fish in tank.fish}
    return results, weights


def probe(seed):
    weights = None
    calm_weights = None
    for scenario in range(6):
        _, weights = episode(seed, scenario, "dynamic", weights)
        _, calm_weights = episode(seed, scenario, "dynamic", calm_weights, storm=False)
    baseline, _ = episode(seed, 6, "fixed")
    trained, _ = episode(seed, 6, "fixed", weights)
    calm_trained, _ = episode(seed, 6, "fixed", calm_weights)
    return {"seed": seed, "trained": trained, "calm_trained": calm_trained, "baseline": baseline,
            "difference": {key: trained[key] - baseline[key] for key in baseline},
            "difference_from_calm_training": {key: trained[key] - calm_trained[key] for key in baseline}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dni", type=int, default=30)
    parser.add_argument("--ziarna", type=int, nargs="+", default=[3, 334, 947, 3510, 4581, 54027, 76515, 90831])
    parser.add_argument("--jobs", type=int, default=4)
    args = parser.parse_args()
    if args.dni < 2 or args.jobs < 1 or len(args.ziarna) != len(set(args.ziarna)):
        parser.error("Podaj co najmniej dwie doby, dodatnią liczbę procesów i niepowtarzające się ziarna.")
    jobs = [(seed, args.dni, learning, storms) for seed in args.ziarna
            for learning in ("dynamic", "fixed") for storms in (True, False)]
    if args.jobs == 1:
        results = list(map(run, jobs))
        probes = list(map(probe, args.ziarna))
    else:
        with ProcessPoolExecutor(max_workers=min(args.jobs, len(jobs))) as pool:
            results = list(pool.map(run, jobs))
            probes = list(pool.map(probe, args.ziarna))
    summary = {("burze" if storms else "spokojnie") + "_" + learning: summarize([
        row for row in results if row["storms"] == storms and row["learning"] == learning
    ]) for learning in ("dynamic", "fixed") for storms in (True, False)}
    print(json.dumps({"days": args.dni, "summary": summary, "paired_dynamic_minus_fixed": paired_results(results),
                      "held_out_storm_probes": probes, "runs": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
