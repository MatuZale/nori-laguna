"""Powtarzalne porównanie uczenia i zachowań akwarium. Wynik w JSON na stdout."""

import argparse
import json
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from math import cos, sin
from statistics import mean, median

from akwarium import DEMO_START, STEP
from model import Aquarium, DEFAULTS, DEMO_DAY_SECONDS, distance, angle_delta
from network import learned_edges, new_network


VARIANTS = {
    "stale": ("fixed", False, False),
    "po_posilku": ("meal", True, True),
    "dynamiczne": ("dynamic", True, True),
    "dynamiczne_stala_topologia": ("dynamic", True, False),
}
SEEDS = (334, 721, 1729, 512, 54027, 12711)
HORIZON = 6.0
SCENARIOS = ((90, 28, 1.0), (-96, -29, 0.5), (121, -36, 2.65), (-107, 48, -1.65),
             (194, 24, 2.84), (-203, -22, 0.04), (210, -22, -2.84), (-178, 95, 0.66))


def approach(world, source, learned, energy, scenario):
    fish = deepcopy(source)
    original = fish["network"]
    links = [
        [src, dst, weight if learned else original["birth_weights"][index]]
        for index, (src, dst, weight) in enumerate(original["links"])
    ]
    dx, dy, start_heading = scenario
    fish.update(x=352.0, y=165.0, energy=energy, heading=start_heading,
                direction=start_heading, speed=38.0, action=0, fear=0.0, hiding=False,
                network=new_network({"nodes": original["nodes"], "links": links}))
    world.data["fish"] = [fish]
    world.data["motion"] = 0.0
    world.data["food"] = [{"x": fish["x"] + dx, "y": fish["y"] + dy}]
    for tick in range(int(HORIZON / STEP)):
        world.data["motion"] += STEP
        if tick % 2 == 0:
            world._think(fish)
        world._swim(fish, STEP, 0.0)
        if not world.data["food"]:
            return True, (tick + 1) * STEP
    return False, HORIZON


def assay(fish, satiety):
    world = Aquarium("demo", 1, DEMO_START, learning="fixed", satiety=satiety)
    selected = sorted(fish, key=lambda item: item["id"])
    if len(selected) > 8:
        selected = [selected[round(i * (len(selected) - 1) / 7)] for i in range(8)]
    results = {"glod": [[], []], "sytosc": [[], []]}
    for agent in selected:
        for group, energy in (("glod", 0.34), ("sytosc", 0.82)):
            for index, is_learned in enumerate((False, True)):
                for condition in SCENARIOS:
                    results[group][index].append(approach(world, agent, is_learned, energy, condition))
    return {
        group: {
            field: {"trafienia": sum(hit for hit, _ in trials), "proby": len(trials),
                    "sredni_czas_z_limitem_s": round(mean(delay for _, delay in trials), 4)}
            for field, trials in zip(("przy_narodzinach", "obecne"), samples)
        }
        for group, samples in results.items()
    }


def one_run(job):
    variant, seed, days, satiety = job
    learning, weights, topology = VARIANTS[variant]
    world = Aquarium("demo", seed, DEMO_START, learning=learning,
                     evolve_weights=weights, evolve_topology=topology, satiety=satiety)
    total = int(days * DEMO_DAY_SECONDS / STEP)
    window_start = total // 2
    counts = {"glodne": [0, 0], "syte": [0, 0]}
    styles = {}
    cohesion = [0, 0]
    nodes = []
    population = [len(world.fish), len(world.fish)]
    for tick in range(total):
        world.advance(STEP)
        n = len(world.fish)
        population = [min(population[0], n), max(population[1], n)]
        if tick < window_start or tick % 6 != 0:
            continue
        present = world._present()
        for fish in present:
            energy = fish["energy"]
            if energy < 0.50 or energy >= 0.75:
                bucket = counts["glodne" if energy < 0.50 else "syte"]
                bucket[0] += int(fish["action"] == 1)
                bucket[1] += 1
            if not world.data["food"]:
                samples = styles.setdefault(fish["id"], [0, 0])
                samples[0] += int(fish["action"] == 2)
                samples[1] += 1
            nearest = min((other for other in present if other is not fish),
                          key=lambda other: distance(fish, other), default=None)
            if nearest is not None:
                aligned = abs(angle_delta(fish["heading"], nearest["heading"])) < 0.61
                cohesion[0] += int(aligned and distance(fish, nearest) < 55)
                cohesion[1] += 1
            nodes.append(len(fish["network"]["nodes"]))
    birth_rows = [item for kind, item in world.events if kind == "birth" and item["source"] != "founder"]
    observed = [school / samples for school, samples in styles.values() if samples >= 65]
    guest = world._guest()
    return {
        "wariant": variant, "ziarno": seed, "doby": days, "populacja": population,
        "narodziny": world.data["births"], "z_rezerwy": world.data["rescues"],
        "mutacje_struktury": world.data["network_growths"],
        "potomkowie_z_wagami_po_uczeniu": world.data["inherited_learning"],
        "maks_neurony": max([3, *[len(item["network"]["nodes"]) for item in birth_rows]]),
        "srednie_neurony_w_drugiej_polowie": round(mean(nodes), 4),
        "zmienione_wagi_u_zywych_na_koncu": sum(learned_edges(fish["network"]) for fish in world.fish),
        "zerowanie": counts, "plyna_blisko_i_razem": cohesion,
        "obserwacja_bez_pokarmu": {
            "ryby": len(observed), "czesto_w_lawicy": sum(x >= 0.60 for x in observed),
            "rzadko_w_lawicy": sum(x <= 0.15 for x in observed),
        },
        "proby_podejscia": assay([fish for fish in world.fish if fish is not guest], satiety),
    }


def summarize(runs):
    summaries = {}
    for name in VARIANTS:
        group = [observation for observation in runs if observation["wariant"] == name]
        if not group:
            continue
        probes = {}
        for state in ("glod", "sytosc"):
            sets = {field: [run["proby_podejscia"][state][field] for run in group]
                    for field in ("przy_narodzinach", "obecne")}
            probes[state] = {
                field: {
                    "trafienia": sum(row["trafienia"] for row in rows),
                    "proby": sum(row["proby"] for row in rows),
                    "sredni_czas_z_limitem_s": round(mean(row["sredni_czas_z_limitem_s"] for row in rows), 3),
                }
                for field, rows in sets.items()
            }
            changes = [100 * (b["trafienia"] - a["trafienia"]) / a["proby"]
                       for a, b in zip(sets["przy_narodzinach"], sets["obecne"])]
            probes[state]["zmiana_skutecznosci_pp_po_ziarnach"] = [round(value, 2) for value in changes]
        behavior = {}
        for state in ("glodne", "syte"):
            sums = [sum(run["zerowanie"][state][i] for run in group) for i in range(2)]
            behavior[state] = round(100 * sums[0] / max(1, sums[1]), 2)
        totals = {
            key: sum(run[key] for run in group)
            for key in ("narodziny", "z_rezerwy", "mutacje_struktury", "potomkowie_z_wagami_po_uczeniu")
        }
        summaries[name] = {
            **totals,
            "maks_neurony": max(run["maks_neurony"] for run in group),
            "mediana_sredniej_neuronow": round(median(run["srednie_neurony_w_drugiej_polowie"] for run in group), 3),
            "obserwacja_bez_pokarmu": {
                field: sum(run["obserwacja_bez_pokarmu"][field] for run in group)
                for field in ("ryby", "czesto_w_lawicy", "rzadko_w_lawicy")
            },
            "wybor_zerowania_pct": behavior,
            "blisko_i_w_jednym_kierunku_pct": round(100 * sum(run["plyna_blisko_i_razem"][0] for run in group)
                                                    / sum(run["plyna_blisko_i_razem"][1] for run in group), 2),
            "proby_podejscia": probes,
        }
    return summaries


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dni", type=int, default=36)
    parser.add_argument("--ziarna", type=int, nargs="+", default=SEEDS)
    parser.add_argument("--wariant", choices=VARIANTS, nargs="+", default=list(VARIANTS))
    parser.add_argument("--procesy", type=int, default=3)
    parser.add_argument("--bez-sytosci", action="store_true", help="Odtworzenie pilotażu bez ograniczenia żerowania.")
    args = parser.parse_args()
    if args.dni < 1 or args.procesy < 1:
        parser.error("Liczby dób i procesów muszą być dodatnie.")
    jobs = [(name, seed, args.dni, not args.bez_sytosci) for name in args.wariant for seed in args.ziarna]
    if args.procesy == 1:
        result = list(map(one_run, jobs))
    else:
        with ProcessPoolExecutor(max_workers=args.procesy) as workers:
            result = list(workers.map(one_run, jobs))
    print(json.dumps({
        "parametry": {"doby": args.dni, "ziarna": args.ziarna, "limit_proby_s": HORIZON, "sytosc": not args.bez_sytosci,
                      "porcja_domyslna": DEFAULTS["ration"],
                      "polozenia_i_kierunek": SCENARIOS, "energie_proby": [0.34, 0.82],
                      "obserwacja": "Co 0,6 s w drugiej połowie. Styl liczony po ≥65 próbkach danej ryby bez pokarmu."},
        "podsumowanie": summarize(result), "przebiegi": result,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
