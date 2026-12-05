"""Sprawdza dziedziczenie i porównuje decyzje ryb z różnych pokoleń w tych samych warunkach."""

import argparse
import json
import sqlite3
from contextlib import closing
from copy import deepcopy
from pathlib import Path
from statistics import mean

from akwarium import DEMO_START, STEP
from model import Aquarium, DEMO_DAY_SECONDS
from network import ESCAPE, new_network


SEEDS = (334, 721, 1729, 512, 54027, 12711)
ENERGIES = (0.30, 0.52, 0.74)
SHARK_DISTANCES = (40, 80, 120, 160)


def read_pedigree(path):
    uri = path.resolve().as_uri() + "?mode=ro"
    with closing(sqlite3.connect(uri, uri=True)) as db:
        db.execute("BEGIN")
        births = [json.loads(row[0]) for row in db.execute("SELECT body FROM births ORDER BY id")]
        deaths = db.execute("SELECT COUNT(*) FROM deaths").fetchone()[0]
    return births, deaths


def simulated_pedigree(seed, days):
    world = Aquarium("demo", seed, DEMO_START)
    for _ in range(round(days * DEMO_DAY_SECONDS / STEP)):
        world.advance(STEP)
    return [row for kind, row in world.events if kind == "birth"], world.data["deaths"]


def flee_choices(world, record):
    # Use the birth record, including parental effects. Personal memories start empty.
    network = record.get("network")
    if not network or ESCAPE not in network["nodes"] or "boldness" not in record["traits"]:
        return None
    template = world.fish[0]
    shark = world._guest()
    count = 0
    for energy in ENERGIES:
        for gap in SHARK_DISTANCES:
            fish = deepcopy(template)
            fish.update(x=320.0, y=155.0, heading=0.0, energy=energy,
                        network=new_network(network), traits=record["traits"])
            shark.update(x=320.0 + gap, y=155.0)
            for _ in range(12):
                world._think(fish, [fish, shark], shark)
            count += fish["action"] == 3
    return count


def analyze(births, deaths):
    world = Aquarium("demo", 1, DEMO_START, learning="fixed")
    world.data["food"] = [{"x": 341.0, "y": 155.0}]
    parents = {row["id"]: row for row in births}
    group_scores = {"G0": [], "G3+_z_par": []}
    missing_tests = 0
    descendants = [row for row in births if row["source"] != "founder"]
    inherited_neurons = 0
    example = None
    for row in births:
        pedigree = [parents[identifier] for identifier in row["parents"] if identifier in parents]
        for parent in pedigree:
            mutation = parent["mutations"].get("topology", {})
            if mutation.get("kind") != "neuron":
                continue
            node = mutation["node"]
            if node not in row.get("network", {}).get("nodes", ()):
                continue
            # Count only births where the origin of this node is unambiguous.
            if len(pedigree) != 2 or any(node in other.get("network", {}).get("nodes", ())
                                        for other in pedigree if other is not parent):
                continue
            inherited_neurons += 1
            if example is None:
                example = {"rodzic": parent["id"], "dziecko": row["id"], "neuron": node,
                           "pokolenia": [parent["generation"], row["generation"]]}
        if row.get("sprite") == "matuzale":
            continue
        if row["source"] == "founder":
            group = "G0"
        elif row["generation"] >= 3 and row["source"] == "pair":
            group = "G3+_z_par"
        else:
            continue
        score = flee_choices(world, row)
        if score is None:
            missing_tests += 1
        else:
            group_scores[group].append(score)
    scenarios = len(ENERGIES) * len(SHARK_DISTANCES)
    assays = {key: {"ryby": len(scores), "ucieczki": sum(scores), "proby": len(scores) * scenarios,
                    "udzial_proc": round(100 * mean(scores) / scenarios, 2) if scores else None}
              for key, scores in group_scores.items()}
    return {
        "zalozyciele": [row["id"] for row in births if row["source"] == "founder"],
        "narodziny_z_par": sum(row["source"] == "pair" for row in descendants),
        "narodziny_z_rezerwy": sum(row["source"] == "bank" for row in descendants),
        "zgony": deaths, "najwyzsze_pokolenie": max((row["generation"] for row in births), default=None),
        "narodziny_ze_zmiana_budowy": sum("topology" in row["mutations"] for row in descendants),
        "przekazania_nowego_neuronu_z_rodzica_na_dziecko": inherited_neurons,
        "przyklad_przekazania": example, "decyzje_przy_rekinie": assays,
        "pominiete_proby_ryb_bez_zapisu_obwodu_ucieczki": missing_tests,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baza", type=Path, help="Odczytaj rodowód z bazy SQLite akwarium.")
    parser.add_argument("--dni", type=int, default=36)
    parser.add_argument("--ziarna", type=int, nargs="+", default=SEEDS)
    args = parser.parse_args()
    if args.dni < 1:
        parser.error("Podaj dodatnią liczbę dób.")
    if args.baza:
        try:
            births, deaths = read_pedigree(args.baza)
        except sqlite3.Error as exc:
            parser.error(f"Nie udało się odczytać rodowodu z {args.baza}. {exc}")
        runs = [analyze(births, deaths)]
    else:
        runs = [{"ziarno": seed, **analyze(*simulated_pedigree(seed, args.dni))} for seed in args.ziarna]
    print(json.dumps({
        "zrodlo": str(args.baza) if args.baza else "symulacja", "doby_na_przebieg": None if args.baza else args.dni,
        "energie": ENERGIES, "odleglosci_rekina": SHARK_DISTANCES,
        "metoda": "Każdy mieszkaniec G0 i każdy potomek pary od G3 dostaje 12 identycznych prób. "
                  "Sieć z dnia narodzin wybiera reakcję po 12 krokach decyzyjnych przy nieruchomym "
                  "pokarmie i rekinie. Pamięć osobnicza jest pusta, a uczenie w próbie wyłączone. "
                  "Udział ucieczek mierzy skłonność do wyboru tej reakcji. Jednostką powtórzenia jest całe akwarium.",
        "przebiegi": runs,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
