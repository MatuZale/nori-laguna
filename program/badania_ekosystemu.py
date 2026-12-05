"""Porównanie reakcji na Matuzale i przebiegów kilku pokoleń."""

import argparse
from copy import deepcopy
import json
from math import hypot

from akwarium import DEMO_START, STEP
from ecosystem import SIGN_LOOKOUT
from model import ACTIONS, Aquarium, DEMO_DAY_SECONDS


SEEDS = (334, 721, 1729, 512, 54027, 12711)


def response(fish_name, energy, gap, with_shark=True):
    world = Aquarium("demo", 54027, DEMO_START)
    world.request_visit()
    fish = next(item for item in world.fish if item["name"] == fish_name)
    shark = world._guest()
    fish.update(x=320.0, y=155.0, heading=0.0, energy=energy)
    shark.update(x=320.0 + gap, y=155.0)
    world.data["food"] = [{"x": 341.0, "y": 155.0}]
    if not with_shark:
        world._finish_visit()
    present = [fish, shark] if with_shark else [fish]
    for _ in range(12):
        world._think(fish, present, shark if with_shark else None)
    action = ACTIONS[fish["action"]]
    fear = round(fish["fear"], 3)
    after = deepcopy(fish)
    for _ in range(24):
        world._think(after, [after], None)
    return {
        "ryba": fish_name, "energia": energy, "odleglosc": gap, "rekin": with_shark,
        "reakcja": action, "alarm": fear, "po_odejsciu_rekina": ACTIONS[after["action"]],
    }


def one_run(seed, days):
    world = Aquarium("demo", seed, DEMO_START)
    sizes = [len(world.fish)]
    residents, visitors, approaches = set(), set(), set()
    last_directed, last_visits = {}, {}
    arrivals = 0
    for _ in range(round(days * DEMO_DAY_SECONDS / STEP)):
        world.advance(STEP)
        sizes.append(len(world.fish))
        for fish in world.fish:
            identifier = fish["id"]
            if identifier == world.data["visitor"]["fish_id"]:
                continue
            residents.add(identifier)
            motion = world.data["motion"]
            count = fish.get("sign_memory", {}).get("visits", 0)
            if count > last_visits.get(identifier, 0):
                visitors.add(identifier)
                # Require directed swimming outside the contact radius shortly before entry.
                if motion - last_directed.get(identifier, -1000) <= 1.0:
                    approaches.add(identifier)
                    arrivals += 1
                last_visits[identifier] = count
            if fish.get("watching_sign") and hypot(fish["x"] - SIGN_LOOKOUT[0], fish["y"] - SIGN_LOOKOUT[1]) > 24:
                last_directed[identifier] = motion
    visits = [record for kind, record in world.events if kind == "visit"]
    return {"ziarno": seed, "populacja": [min(sizes), max(sizes)],
            "narodziny": world.data["births"], "zgony": world.data["deaths"],
            "przyczyny_smierci": world.data["death_causes"], "z_rezerwy": world.data["rescues"],
            "najwyzsze_pokolenie": max(map(int, world.data["cohorts"])),
            "zakonczone_wizyty": len(visits),
            "tablica": {"mieszkancy": len(residents), "ryby_w_zasiegu_kontaktu": len(visitors),
                        "ryby_ze_skutecznym_podejsciem": len(approaches), "skuteczne_podejscia": arrivals},
            "reakcje": {key: sum(item[key] for item in visits) for key in ("seen", "fled", "ate", "hid")},
            "wizyty": [{key: value for key, value in item.items() if key != "responses"} for item in visits]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dni", type=int, default=36)
    parser.add_argument("--ziarna", type=int, nargs="+", default=SEEDS)
    args = parser.parse_args()
    if args.dni < 1:
        parser.error("Liczba dób musi być dodatnia.")
    comparison = [response(name, energy, gap, threat)
                  for name in ("Nori", "Figa", "Mango") for energy in (0.30, 0.86)
                  for gap in (48, 80, 117) for threat in (False, True)]
    runs = [one_run(seed, args.dni) for seed in args.ziarna]
    total = {key: sum(run[key] for run in runs) for key in ("narodziny", "zgony", "z_rezerwy", "zakonczone_wizyty")}
    total["reakcje"] = {key: sum(run["reakcje"][key] for run in runs) for key in ("seen", "fled", "ate", "hid")}
    total["tablica"] = {key: sum(run["tablica"][key] for run in runs) for key in runs[0]["tablica"]}
    print(json.dumps({"doby_na_przebieg": args.dni, "podsumowanie": total,
                      "samo_zagrozenie": comparison, "przebiegi": runs},
                     ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
