"""A persistent population of fish with inherited recurrent neural controllers."""

import json
from datetime import datetime, time, timedelta
from math import atan2, ceil, cos, hypot, pi, sin, sqrt
from pathlib import Path
from zoneinfo import ZoneInfo

import behavior
import body
import ecosystem
import habitat
import profiles
import weather
from network import (BASE_LINKS, BURST_ACTION, INSPECT_ACTION, REST_ACTION, activate, adapt, add_escape, add_weather,
                     connect_behavior, connect_traits, expand_weather, from_offsets, inherit_network, learned_edges,
                     new_place_memory, observe_place, preferred_place, snapshot)


WARSAW = ZoneInfo("Europe/Warsaw")
WIDTH, HEIGHT = 720, 330
FEED_STATIONS = {"left": (69, 109), "right": (WIDTH - 69, 109), "sign": ecosystem.SIGN_LOOKOUT}
HOURS_PER_DAY = 24
DEMO_DAY_SECONDS = 22
MIN_TARGET, MAX_TARGET, POPULATION_MARGIN = 8, 32, 4
MATURITY_HOURS = 32
PAIR_ENERGY_MINIMUM = 0.42
PARENT_ENERGY_RESERVE = 0.31
PAIR_ENERGY_PER_YOUNG = 0.045
SOCIAL_RADIUS = 145
FOOD_LIFETIME_HOURS = 6.5
SPARSE_FOOD_LIFETIME_HOURS = 24.0
FOOD_REFERENCE_POPULATION = 18
CASTLE_DOOR = (376, 299)
OUTSIDE_MARGIN = 70
TRAITS = ("hue", "length", "tail", "pattern", "curiosity", "schooling", "boldness")
WEATHER_TRAITS = (*TRAITS, *body.BODY_TRAITS)
ACTIONS = ("Eksploruje", "Szuka pokarmu", "Trzyma się ławicy", "Ucieka")
WEATHER_ACTIONS = (*ACTIONS[:3], "Schodzi głębiej", "Płynie do zamku", "Dryfuje", "Pływa zrywami", "Obserwuje")
BOLDNESS = {"nori": 0.43, "figa": 0.25, "mango": 0.78, "matuzale": 0.68}
DEFAULTS = {"target": 18, "mutation": 20, "feed_at": "20:00", "ration": 2.3, "layout": "spread"}
FOUNDERS = json.loads((Path(__file__).parent / "web/nori.json").read_text(encoding="utf-8"))["fish"]
FOUNDER_PLACES = ((147, 83), (348, 120), (563, 224), (294, 249))


def clamp(value, minimum, maximum):
    return min(max(value, minimum), maximum)


def distance(a, b):
    return hypot(a["x"] - b["x"], a["y"] - b["y"])


def angle_delta(target, current):
    return atan2(sin(target - current), cos(target - current))


def parse_settings(raw):
    if not isinstance(raw, dict):
        raise ValueError("Oczekiwano ustawień akwarium.")
    target = raw.get("target")
    mutation = raw.get("mutation")
    feed_at = raw.get("feed_at")
    ration = raw.get("ration")
    layout = raw.get("layout")
    if type(target) is not int or not MIN_TARGET <= target <= MAX_TARGET:
        raise ValueError("Cel populacji musi wynosić od 8 do 32.")
    if type(mutation) is not int or not 0 <= mutation <= 50:
        raise ValueError("Szansa mutacji musi wynosić od 0 do 50%.")
    if not isinstance(feed_at, str) or len(feed_at) != 5 or feed_at[2] != ":":
        raise ValueError("Podaj godzinę w formacie GG:MM.")
    try:
        scheduled_time = time.fromisoformat(feed_at)
    except ValueError:
        raise ValueError("Podaj poprawną godzinę karmienia.") from None
    if scheduled_time.isoformat(timespec="minutes") != feed_at:
        raise ValueError("Podaj godzinę w formacie GG:MM.")
    if type(ration) not in (int, float) or not 0.5 <= ration <= 3:
        raise ValueError("Porcja na rybę musi wynosić od 0,5 do 3.")
    if layout not in ("spread", "focused", *FEED_STATIONS):
        raise ValueError("Wybierz sposób i miejsce podawania pokarmu.")
    settings = {"target": target, "mutation": mutation, "feed_at": feed_at, "ration": ration, "layout": layout}
    if "supply" in raw or "ecosystem" in raw:
        if raw.get("supply") not in habitat.SUPPLIES or type(raw.get("ecosystem")) is not bool:
            raise ValueError("Niepoprawne ustawienia ekosystemu.")
        settings.update(supply=raw["supply"], ecosystem=raw["ecosystem"])
    return settings


def inherit_traits(first, second, chance, random, names=TRAITS):
    traits = {}
    changes = {}
    for name in names:
        base = (first if random() < 0.5 else second)["traits"][name]
        if random() < chance:
            varied = base + 0.17 * (2 * random() - 1)
            value = varied % 1.0 if name == "hue" else clamp(varied, 0.04, 0.96)
            if value != base:
                changes[name] = [round(base, 4), round(value, 4)]
        else:
            value = base
        traits[name] = value
    return traits, changes


class Aquarium:
    def __init__(self, mode, seed, clock, saved=None, *, learning="dynamic",
                 evolve_weights=True, evolve_topology=True, satiety=True, learn_places=True, sign_light=True,
                 weather_demo=False):
        self.mode = mode
        self.weather_demo = weather_demo
        self.learning = learning
        self.learn_places = learn_places
        self.sign_light = sign_light
        self.evolve_weights = evolve_weights
        self.evolve_topology = evolve_topology
        self.satiety = satiety
        self.events = []
        if saved is not None:
            if (saved.get("version") not in (1, 2, 3) or saved.get("mode") != mode
                    or ("weather" in saved) != weather_demo):
                raise ValueError("Plik danych należy do innego trybu lub formatu.")
            self.data = saved
            if saved["version"] == 1:
                self._upgrade()
            if saved["version"] == 2:
                self._upgrade_ecosystem()
            if weather_demo and self.data["weather"].setdefault("learning", learning) != learning:
                raise ValueError("Zapis demo należy do innego wariantu uczenia.")
            if weather_demo:
                self.settings.setdefault("ecosystem", False)
                self.settings.setdefault("supply", "steady")
                residents = [*self.fish, *self.data["bank"]]
                lineage = self.data["visitor"].get("lineage")
                if lineage is not None:
                    residents.append(lineage)
                for resident in residents:
                    body.complete_traits(resident["traits"])
                    connect_traits(resident["network"])
                    connect_behavior(resident["network"])
                    expand_weather(resident["network"], self.data["weather"]["seed"], resident["id"])
            for fish in self.fish:
                if "place_memory" not in fish["network"]:
                    fish["network"]["place_memory"] = new_place_memory()
            return
        self.data = {
            "version": 3, "mode": mode, "clock": clock, "hours": 0.0, "motion": 0.0,
            "random": seed & 0xFFFFFFFF, "settings": dict(DEFAULTS), "next_id": 1,
            "next_node": 3, "nori_founders": True,
            "fish": [], "food": [], "bank": [], "cohorts": {}, "recent": [],
            "births": 0, "rescues": 0, "mutants": 0, "automatic_feeds": 0,
            "network_growths": 0, "inherited_learning": 0,
            "deaths": 0, "death_causes": dict.fromkeys(ecosystem.DEATH_CAUSES, 0), "recent_deaths": [],
            "feed_count": 0, "last_auto": None, "last_feed": None,
            "pair_after": 0.9, "think_after": 0.0,
        }
        founders = list(zip(FOUNDERS, FOUNDER_PLACES, strict=True))
        if weather_demo:
            self.data["weather"] = {"seed": seed, "mode": "auto", "changed": 0.0, "learning": learning}
            founders = [(sprite, place) for sprite, place in founders if sprite != "matuzale"]
        for sprite, place in founders:
            traits = self._founder_traits(sprite)
            if weather_demo:
                traits.update(zip(body.BODY_TRAITS, body.FOUNDER_FINS[sprite], strict=True))
            offsets = [(2 * self.random() - 1) * 0.11 for _ in BASE_LINKS]
            network = add_escape(from_offsets(offsets))
            if weather_demo:
                add_weather(network)
            fish = self._add(traits, network, place, [], 0, {}, "founder", sprite=sprite)
            self._remember(fish)
        if weather_demo:
            for index, form in enumerate(body.FOUNDER_FORMS):
                parent = self.fish[index % 3]
                traits, _ = inherit_traits(parent, parent, 0.8, self.random)
                traits.update(zip(("hue", "length", "tail", "pattern", *body.BODY_TRAITS), form, strict=True))
                offsets = [(2 * self.random() - 1) * 0.27 for _ in BASE_LINKS]
                network = add_escape(from_offsets(offsets))
                add_weather(network)
                self._add(traits, network, self._position(), [], 0, {}, "founder")
            self.data["visitor"] = ecosystem.new_visitor(seed, None, 0.0, mode)
            self.settings.update(ration=1.8, feed_at="12:00", ecosystem=False, supply="steady")
            return
        guest = self.fish[-1]
        guest["life"] *= 2.4
        self.data["visitor"] = ecosystem.new_visitor(seed, guest["id"], 0.0, mode)
        self.data["visitor"]["lineage"] = self.data["bank"][-1]

    @staticmethod
    def _founder_traits(sprite):
        traits = dict(zip(TRAITS[:-1], FOUNDERS[sprite]["traits"], strict=True))
        traits["boldness"] = BOLDNESS[sprite]
        return traits

    def _upgrade(self):
        for fish in [*self.fish, *self.data["bank"]]:
            fish["network"] = from_offsets(fish.pop("weights"), fish.pop("activity", None))
            fish["sprite"] = None
            fish["name"] = None
        for aggregate in self.data["cohorts"].values():
            aggregate["total_neurons"] = aggregate["count"] * 3
        self.data.update({
            "version": 2, "next_node": 3,
            "network_growths": 0, "inherited_learning": 0, "nori_founders": False,
        })

    def _upgrade_ecosystem(self):
        for fish in [*self.fish, *self.data["bank"]]:
            add_escape(fish["network"])
            fish["traits"].setdefault("boldness", BOLDNESS.get(fish["sprite"], 0.5))
        for fish in self.fish:
            fish.update(fear=0.0, hiding=False, spent=0.0, meals=0, energy_cause="hunger")
        guest = next((fish for fish in self.fish if fish["name"] == "Matuzale"), None)
        if guest:
            guest["life"] = max(guest["life"], guest["age"] + 180)
        self.data.update({
            "version": 3, "deaths": 0, "death_causes": dict.fromkeys(ecosystem.DEATH_CAUSES, 0),
            "recent_deaths": [],
            "visitor": ecosystem.new_visitor(self.data["random"], guest["id"] if guest else None,
                                            self.data["motion"], self.mode),
        })

    @property
    def settings(self):
        return self.data["settings"]

    @property
    def fish(self):
        return self.data["fish"]

    @property
    def bounds(self):
        target = self.settings["target"]
        return target - POPULATION_MARGIN, target + POPULATION_MARGIN

    def _next_neuron(self):
        value = self.data["next_node"]
        self.data["next_node"] += 1
        return value

    def random(self):
        self.data["random"] = (1664525 * self.data["random"] + 1013904223) & 0xFFFFFFFF
        return self.data["random"] / 4294967296

    def _position(self):
        return WIDTH * (0.09 + 0.82 * self.random()), HEIGHT * (0.12 + 0.76 * self.random())

    def _add(self, traits, network, position, parents, generation, changes, source, *, sprite=None, imprints=()):
        founder = source == "founder"
        identifier = self.data["next_id"]
        if self.weather_demo:
            expand_weather(network, self.data["weather"]["seed"], identifier)
        heading = self.random() * 2 * pi
        life = 115 + 62 * self.random()
        age = 34 + 63 * self.random() if founder else 0.0
        energy = 0.64 + 0.28 * self.random() if founder else 0.62
        name = FOUNDERS[sprite]["name"] if founder and sprite else None
        fish = {
            "id": identifier, "traits": traits, "network": network, "generation": generation,
            "name": name, "sprite": sprite,
            "x": position[0], "y": position[1], "heading": heading, "direction": heading,
            "speed": 38.0, "phase": self.random() * 2 * pi, "energy": energy,
            "age": age, "life": life, "ready": self.data["hours"] + (2.0 if founder else MATURITY_HOURS),
            "action": 0, "fear": 0.0, "hiding": False, "spent": 0.0, "meals": 0, "energy_cause": "hunger",
        }
        self.data["next_id"] += 1
        if self.weather_demo and len(parents) == 2:
            fish["first_day"] = profiles.first_day(identifier, parents)
        self.fish.append(fish)
        cohort = self.data["cohorts"].setdefault(str(generation), {
            "count": 0, "length": 0.0, "tail": 0.0, "curiosity": 0.0, "schooling": 0.0, "total_neurons": 0,
        })
        cohort["count"] += 1
        cohort["total_neurons"] += len(network["nodes"])
        for key in ("length", "tail", "curiosity", "schooling"):
            cohort[key] += traits[key]
        record = {
            "id": identifier, "parents": parents, "generation": generation, "traits": traits,
            "name": name, "sprite": sprite, "network": snapshot(network), "inherited_learning": list(imprints),
            "mutations": changes, "source": source, "at": self.local_time().isoformat(timespec="seconds"),
        }
        self.events.append(("birth", record))
        if not founder:
            self.data["births"] += 1
            self.data["rescues"] += int(source == "bank")
            self.data["mutants"] += int(bool(changes))
            self.data["network_growths"] += int("topology" in changes)
            self.data["inherited_learning"] += int(bool(imprints))
            self.data["recent"] = [record, *self.data["recent"][:7]]
        return fish

    def _remember(self, fish):
        bank = self.data["bank"]
        candidate = {key: fish[key] for key in ("id", "traits", "sprite", "generation")}
        candidate["network"] = snapshot(fish["network"])
        if fish["sprite"] == "matuzale" and "visitor" in self.data:
            self.data["visitor"]["lineage"] = candidate
        self.data["bank"] = bank = [prior for prior in bank if prior["id"] != fish["id"]]
        bank.append(candidate)
        del bank[:-64]

    def _hatch(self, first, second, source, position, visitor=False):
        chance = self.settings["mutation"] / 100
        traits, changes = inherit_traits(first, second, chance, self.random, WEATHER_TRAITS if self.weather_demo else TRAITS)
        network, mutations, imprints = inherit_network(
            first, second, chance, self.random, self._next_neuron,
            evolve_weights=self.evolve_weights, evolve_topology=self.evolve_topology,
        )
        changes.update(mutations)
        sprite = (first if self.random() < 0.5 else second)["sprite"]
        if visitor:
            sprite = "matuzale"
        elif sprite == "matuzale":
            sprite = next((parent["sprite"] for parent in (first, second)
                           if parent["sprite"] and parent["sprite"] != "matuzale"), "nori")
        generation = max(first["generation"], second["generation"]) + 1
        return self._add(traits, network, position, [first["id"], second["id"]], generation, changes, source,
                         sprite=sprite, imprints=imprints)

    def _guest(self):
        identifier = self.data["visitor"]["fish_id"]
        return next((fish for fish in self.fish if fish["id"] == identifier), None)

    def _active_guest(self):
        return self._guest() if self.data["visitor"]["current"] is not None else None

    def _present(self):
        visitor = self.data["visitor"]
        if visitor["current"] is not None:
            return self.fish
        return [fish for fish in self.fish if fish["id"] != visitor["fish_id"]]

    def _next_guest(self):
        if len(self.fish) >= self.bounds[1]:
            return None
        bank = self.data["bank"]
        parent = self.data["visitor"].get("lineage")
        if parent is None:
            parent = next((fish for fish in reversed(bank) if fish["sprite"] == "matuzale"), bank[-1])
        partners = [fish for fish in bank if fish["id"] != parent["id"]]
        mate = partners[int(self.random() * len(partners))]
        guest = self._hatch(parent, mate, "bank", self._position(), visitor=True)
        guest["ready"] = self.data["hours"] + MATURITY_HOURS
        guest["life"] *= 2.4
        self._remember(guest)
        self.data["visitor"]["fish_id"] = guest["id"]
        return guest

    def _begin_visit(self):
        visitor = self.data["visitor"]
        if visitor["current"] is not None:
            return False
        if self.weather_demo:
            guest = None
        else:
            guest = self._guest() or self._next_guest()
            if guest is None:
                return False
        figa = next((fish for fish in self.fish if fish["name"] == "Figa"), None)
        ecosystem.start(visitor, self.data["motion"], self.mode, self.local_time().isoformat(timespec="seconds"),
                        figa["y"] if figa is not None else 159)
        if guest is not None:
            ecosystem.place(visitor, guest, self.data["motion"], WIDTH, 0.0)
        return True

    def request_visit(self):
        if self.mode != "demo" and not self.weather_demo:
            raise ValueError("Ręczna wizyta jest dostępna w trybie testowym.")
        if not self._begin_visit():
            raise ValueError("Matuzale jest już w akwarium lub czeka na wolne miejsce.")
        return self._visitor_view()

    def _finish_visit(self):
        record = ecosystem.finish(self.data["visitor"], self.data["motion"], self.mode)
        if record is not None:
            if self.weather_demo:
                for fish in self.fish:
                    response = record["responses"].get(str(fish["id"]))
                    if response:
                        fish["shark_visits_seen"] = fish.get("shark_visits_seen", 0) + 1
                        if self.learning == "dynamic":
                            familiarity = fish.get("shark_familiarity", 0.0)
                            # Repeated close passes without contact lower the expected risk.
                            fish["shark_familiarity"] = familiarity + (1 - familiarity) * .42 * response.get("proximity", 0)
            self.events.append(("visit", record))

    def _visitor_view(self):
        visitor = self.data["visitor"]
        current = visitor["current"]
        return {"fish_id": visitor["fish_id"], "count": visitor["count"],
                "active": None if current is None else ecosystem.summary(current),
                "last": visitor["last"]}

    def _reproduce(self):
        minimum, maximum = self.bounds
        population = len(self.fish)
        vacancies = maximum - population
        if vacancies <= 0:
            return
        guest_id = self.data["visitor"]["fish_id"]
        ready = [
            fish for fish in self.fish if fish["id"] != guest_id
            and fish["energy"] >= PAIR_ENERGY_MINIMUM and fish["fear"] < 0.46
            and not fish.get("shelter")
            and fish["age"] >= MATURITY_HOURS and fish["ready"] <= self.data["hours"]
        ]
        if len(ready) < 2 or self.random() >= 0.86 * min(1.0, vacancies / (maximum - minimum)):
            return
        start = int(self.random() * len(ready))
        for first in ready[start:] + ready[:start]:
            mate, _ = self._nearest(first, ready, SOCIAL_RADIUS)
            if mate is None:
                continue
            position = (first["x"] + mate["x"]) / 2, (first["y"] + mate["y"]) / 2
            brood = 1
            if population < self.settings["target"]:
                brood += 1
            if population < minimum:
                brood += 1
            energy_budget = min(first["energy"], mate["energy"]) - PARENT_ENERGY_RESERVE
            brood = min(brood, vacancies, int(energy_budget / PAIR_ENERGY_PER_YOUNG))
            cost = brood * PAIR_ENERGY_PER_YOUNG
            for parent in (first, mate):
                parent["energy"] -= cost
                parent["spent"] += cost
                parent["ready"] = self.data["hours"] + 18
                self._remember(parent)
            for _ in range(brood):
                self._hatch(first, mate, "pair", position)
            return

    @staticmethod
    def _nearest(subject, candidates, radius):
        item, nearest = None, radius * radius
        x, y = subject["x"], subject["y"]
        for candidate in candidates:
            if candidate is subject:
                continue
            dx, dy = candidate["x"] - x, candidate["y"] - y
            gap = dx * dx + dy * dy
            if gap < nearest:
                item, nearest = candidate, gap
        return item, 1 - sqrt(nearest) / radius

    @staticmethod
    def _continuous_feedback(fish, meal, proximity, hunger):
        signal = 0.0
        prior = fish.get("food_memory")
        # Credit motion toward the same observed crumb, never a newly spawned one.
        if meal is None:
            fish.pop("food_memory", None)
        else:
            # Moving food has a stable token. Old saves use the fixed crumb position.
            x, y = (meal["token"], None) if "token" in meal else (meal["x"], meal["y"])
            if prior and (x, y) == (prior[0], prior[1]) and fish["action"] == 1:
                progress = clamp((proximity - prior[2]) * 18.75, -1.0, 1.0)
                signal = 0.096 * hunger * progress
            fish["food_memory"] = [x, y, proximity]
        adapt(fish["network"], signal, retention=0.998)

    @staticmethod
    def _danger(fish, shark):
        if shark is None or shark is fish:
            return 0.0
        sight = max(0.0, 1 - distance(fish, shark) / 210)
        if sight > 0:
            _, concealment = ecosystem.cover_distance(fish["x"], fish["y"])
            if concealment < 24:
                sight *= 0.46
        return sight

    def _think(self, fish, present=None, shark=None, night=None, gulls=(), *, rain=0.0, cloud=0.0, passing=None):
        if present is None:
            present, shark = self._present(), self._active_guest()
        # Less underwater contrast dims the food cue under a cloud front.
        food = self.data["food"]
        if self.settings.get("ecosystem") and fish["energy"] < .82:
            food = food + habitat.available(self.data["habitat"])
        meal, meal_signal = self._nearest(fish, food, 225 * (1 - 0.24 * cloud))
        neighbor, social_signal = self._nearest(fish, present, SOCIAL_RADIUS)
        if neighbor is shark:
            neighbor, social_signal = None, 0.0
        traits = fish["traits"]
        hunger = 1 - fish["energy"]
        if self.learning == "dynamic":
            self._continuous_feedback(fish, meal, meal_signal, hunger)
        danger = self._danger(fish, shark)
        turbulence = self._turbulence(fish, rain) if self.weather_demo else 0.0
        sight = self._danger(fish, passing)
        shark_signal = 0.0
        if sight:
            approaching = cos(passing["heading"]) * (fish["x"] - passing["x"]) > 0
            familiarity = fish.get("shark_familiarity", 0.0)
            shark_signal = sight * (1 if approaching else .40) * (1 - .74 * familiarity)
        now = self.data["motion"]
        startle = (behavior.sense_startle(fish, now, neighbor, passing, shark_signal, turbulence)
                   if self.weather_demo else 0.0)
        alarm = max(turbulence, .74 * shark_signal, .84 * startle) if self.weather_demo else danger
        old_fear = fish["fear"]
        fish["fear"] += (0.62 if alarm > old_fear else 0.16) * (alarm - old_fear)
        if shark is not None and danger > 0.04:
            fish["last_shark"] = [shark["x"], shark["y"]]
        fear = fish["fear"]
        boldness = traits["boldness"]
        appetite = clamp((hunger - 0.22) / 0.39, 0.0, 1.0)
        if night is None:
            night = ecosystem.night(self.local_time().hour)
        sign = ecosystem.sense_sign(fish, self.data["hours"], night and self.sign_light and fish is not shark,
                                    appetite, fear, self.learning == "dynamic")
        memory = fish["network"]["place_memory"]
        place = (preferred_place(memory, self.data["hours"])
                 if self.learn_places and meal is None and appetite > 0.0 else None)
        expectation = memory["weights"][place] if place is not None else 0.0
        gull_x = fish["x"]
        interest = 0.0
        if gulls and fish is not shark and fish["y"] < 155:
            gull_x = min((bird[0] for bird in gulls), key=lambda x: abs(x - fish["x"]))
            dx = abs(gull_x - fish["x"])
            interest = (max(0.0, 1 - dx / 185) * (1 - fish["y"] / 155) * traits["curiosity"]
                        * (1 - fear) * (1 - .75 * appetite))
        values = (hunger, meal_signal, hunger * meal_signal, traits["schooling"] * social_signal,
                  fear * (1.13 - 0.40 * boldness))
        biases = (0.16 + 0.52 * traits["curiosity"] + 0.36 * sign + .68 * interest,
                  -0.31 + 1.6 * expectation,
                  -0.11 + 0.31 * traits["schooling"],
                  -0.34 - 0.43 * boldness - 0.25 * hunger)
        forage_gate = appetite * min(1.0, max(4.5 * meal_signal, expectation)) if self.satiety else 1.0
        tolerance = clamp(0.17 + 0.60 * appetite + 0.32 * boldness, 0.0, 1.0)
        forage_gate *= 1 - min(0.94, fear * (1.54 - 0.96 * tolerance))
        escape_gate = clamp((fear - 0.08) * 3.2, 0.0, 1.0)
        shelter_gate = None
        behavior_gates = None
        previous_action = fish["action"]
        if self.weather_demo:
            castle_gap = hypot(fish["x"] - CASTLE_DOOR[0], fish["y"] - CASTLE_DOOR[1])
            refuge = max(0.0, 1 - castle_gap / 235)
            available = self._castle_count() < weather.CASTLE_CAPACITY and self.data["motion"] >= fish.get("shelter_after", 0)
            shelter_gate = min(1.0, rain * 1.45) if available and refuge > 0 else 0.0
            escape_gate = clamp(rain * 1.45, 0.0, 1.0) if rain > 0.08 else 0.0
            escape_gate = max(escape_gate, min(1.0, shark_signal * 2.8))
            if available and refuge > 0:
                shelter_gate = max(shelter_gate, min(1.0, shark_signal * 1.8))
            recovery = min(1.0, .66 * behavior.fatigue(fish) + .52 * behavior.satiety(fish))
            excitement = behavior.excitement(fish, now) * (1 - fear) * (.79 + .21 * traits["curiosity"])
            cue, subject, target = behavior.focus(fish, now, sign, ecosystem.SIGN_LOOKOUT, interest, gull_x,
                                                 passing, sight, shark_signal)
            rest_ready = fish.get("rest_after", 0) <= now < fish.get("rest_until", float("inf"))
            inspect_ready = fish.get("inspect_after", 0) <= now < fish.get("inspect_until", float("inf"))
            rest_gate = (.45 + .62 * recovery) * (1 - max(.94 * appetite, .95 * fear, .83 * excitement))
            focus_gate = min(1.0, 2.25 * cue) * (1 - max(.70 * appetite, .90 * fear))
            behavior_gates = (rest_gate if rest_ready else 0, max(excitement, startle),
                              focus_gate if inspect_ready else 0)
            values = (*values[:4], turbulence, refuge, traits["curiosity"], traits["schooling"],
                      boldness, fish.get("effort", 0.0), body.agility(traits), shark_signal,
                      recovery, excitement, cue, startle)
            # Temperament now enters through the individual's plastic synapses.
            biases = (0.16 + 0.36 * sign + .68 * interest, biases[1], -.11, -.34 - .25 * hunger, -.46, -.24, -.32, -.21)
        fish["action"] = activate(fish["network"], values, biases, fish["action"], forage_gate, escape_gate,
                                  shelter_gate=shelter_gate, behavior_gates=behavior_gates)
        if self.weather_demo:
            for action, name, duration, pause in ((REST_ACTION, "rest", 7 + 4 * recovery, 5 + 6 * traits["curiosity"]),
                                                   (INSPECT_ACTION, "inspect", 4.5 + 4 * traits["curiosity"], 5)):
                if fish["action"] == action and previous_action != action:
                    fish[name + "_until"] = now + duration
                elif previous_action == action and fish["action"] != action:
                    fish.pop(name + "_until", None)
                    fish[name + "_after"] = now + pause
            if fish["action"] != REST_ACTION:
                fish.pop("perch", None)
                fish.pop("rest_style", None)
            if fish["action"] != INSPECT_ACTION:
                fish.pop("interest_target", None)
        phase = self.data["motion"] * 1.38 + fish["phase"]
        direction = fish["heading"] + 0.51 * sin(phase) + 0.21 * sin(0.49 * phase)
        fish["hiding"] = False
        fish["recalling"] = fish["action"] == 1 and place is not None
        fish["watching_sign"] = fish["action"] == 0 and sign > 0.08
        fish["watching_gull"] = fish["action"] == 0 and interest > 0.07
        if self.weather_demo:
            fish["watching_shark"] = fish["action"] == 0 and sight > .16
        if fish["action"] == 1 and meal is not None:
            direction = atan2(meal["y"] - fish["y"], meal["x"] - fish["x"])
        elif fish["recalling"]:
            tx, ty = memory["centers"][place]
            direction = atan2(ty - fish["y"], tx - fish["x"])
            arrived = hypot(tx - fish["x"], ty - fish["y"]) < 44
            if arrived and self.learning == "dynamic":
                search = fish.get("place_search")
                now = self.data["motion"]
                if search is None or search[0] != place:
                    fish["place_search"] = [place, now]
                elif now - search[1] >= 1.5:
                    observe_place(memory, place, tx, ty, False)
                    memory["available_after"][place] = self.data["hours"] + 6.0
                    fish.pop("place_search", None)
            else:
                fish.pop("place_search", None)
        elif fish["action"] == 2 and neighbor is not None:
            approach = clamp((distance(fish, neighbor) - 27) / 52, 0.0, 1.0)
            bearing = atan2(neighbor["y"] - fish["y"], neighbor["x"] - fish["x"])
            direction = neighbor["heading"] + approach * angle_delta(bearing, neighbor["heading"])
        elif self.weather_demo and fish["action"] == 3:
            target_y = HEIGHT * (0.74 + 0.12 * boldness)
            dx = (1 if cos(fish["heading"]) >= 0 else -1) * 34
            direction = atan2(target_y - fish["y"], dx)
        elif self.weather_demo and fish["action"] == 4:
            direction = atan2(CASTLE_DOOR[1] - fish["y"], CASTLE_DOOR[0] - fish["x"])
        elif self.weather_demo and fish["action"] == BURST_ACTION:
            if startle > .14:
                sx, sy = fish["spooked_from"]
                direction = atan2(fish["y"] - sy, fish["x"] - sx)
            else:
                direction = fish["heading"] + 1.13 * sin(now * 5.2 + fish["phase"])
        elif self.weather_demo and fish["action"] == INSPECT_ACTION:
            dx, dy = target[0] - fish["x"], target[1] - fish["y"]
            fish["interest_target"] = subject
            fish["interest_distance"] = hypot(dx, dy)
            direction = atan2(dy, dx)
            if fish["interest_distance"] < 32:
                direction += .8 * (1 if sin(fish["phase"]) >= 0 else -1)
        elif fish["action"] == 3 and "last_shark" in fish:
            x, y = fish["x"], fish["y"]
            sx, sy = fish["last_shark"]
            safe, cover_gap = ecosystem.cover_distance(x, y)
            away = hypot(x - sx, y - sy)
            fish["hiding"] = cover_gap < 24
            if cover_gap < 112 and (fish["hiding"] or hypot(safe[0] - sx, safe[1] - sy) > away + 8):
                direction = atan2(safe[1] - y, safe[0] - x)
            else:
                direction = atan2(y - sy, x - sx)
        elif fish.get("watching_shark") and passing is not None:
            bearing = atan2(passing["y"] - fish["y"], passing["x"] - fish["x"])
            attention = traits["curiosity"] * (1 - shark_signal) * min(1, 2 * sight)
            direction += .72 * attention * angle_delta(bearing, direction)
        elif fish["watching_gull"]:
            bearing = atan2(47 - fish["y"], gull_x - fish["x"])
            direction += min(.84, 2.2 * interest) * angle_delta(bearing, direction)
        elif fish["watching_sign"]:
            sx, sy = ecosystem.SIGN_LOOKOUT
            bearing = atan2(sy - fish["y"], sx - fish["x"])
            direction += min(0.90, 3.0 * sign) * angle_delta(bearing, direction)
        if danger > 0.12:
            ecosystem.expose(self.data["visitor"], fish, fled=fish["action"] == 3, hid=fish["hiding"])
        if sight > .12:
            visitor = self.data["visitor"]
            ecosystem.expose(visitor, fish, fled=fish["action"] == 3, hid=fish["action"] == 4)
            response = visitor["current"]["responses"][str(fish["id"])]
            response["proximity"] = max(sight, response.get("proximity", 0.0))
        if not fish["recalling"]:
            fish.pop("place_search", None)
        fish["direction"] = direction
        if fish is not shark:
            self._consider_shelter(fish)

    def _consider_shelter(self, fish):
        now = self.data["motion"]
        if now < fish.get("shelter_after", 0 if self.weather_demo else 12 + fish["id"] % 9):
            return
        x, y = fish["x"], fish["y"]
        resting = fish["action"] == 0 and fish["energy"] >= 0.68
        gap = hypot(x - CASTLE_DOOR[0], y - CASTLE_DOOR[1])
        if self.weather_demo:
            local_exit = min(x, WIDTH - x) < 64 and 53 < y < 273
            leaving = fish["action"] == REST_ACTION or (
                fish["action"] in (3, BURST_ACTION) and behavior.startle(fish, now) > .18)
            if fish["action"] == 4 and gap < 38 and self._castle_count() < weather.CASTLE_CAPACITY:
                kind, target = "castle", CASTLE_DOOR
            elif leaving and local_exit:
                edge = -OUTSIDE_MARGIN if x < WIDTH / 2 else WIDTH + OUTSIDE_MARGIN
                if any(other["shelter"]["to"][0] == edge for other in self.fish if other.get("shelter")):
                    return
                kind, target = "outside", (edge, y)
            else:
                return
        elif (resting or fish["action"] == 3) and gap < 45:
            kind, target = "castle", CASTLE_DOOR
        elif resting and 74 < y < 247 and min(x, WIDTH - x) < 49:
            kind, target = "outside", (-OUTSIDE_MARGIN if x < WIDTH / 2 else WIDTH + OUTSIDE_MARGIN, y)
        else:
            return
        if not self.weather_demo and any(other.get("shelter") for other in self.fish):
            return
        cruise = body.swim_factors(fish["traits"])[1] if self.weather_demo else 1.0
        travel = max(.5, hypot(target[0] - x, target[1] - y) / (42 * cruise))
        fish["shelter"] = {"kind": kind, "from": [x, y], "to": list(target), "start": now,
                           "travel": travel, "stay": 2.7 + fish["phase"] * .45}
        fish["shelter_after"] = now + (7.5 if self.weather_demo else 76 + fish["phase"] * 13)
        if self.weather_demo:
            if kind == "outside":
                fish["shelter_after"] = now + travel * 2 + fish["shelter"]["stay"] + (12 if self.mode == "demo" else 30)
            fish.pop("perch", None)
            fish.pop("rest_style", None)
        fish["watching_sign"] = fish["recalling"] = fish["watching_gull"] = False

    def _shelter_step(self, fish, seconds, hours, shark, *, rain=0.0):
        route = fish["shelter"]
        travel = route["travel"]
        elapsed = self.data["motion"] - route["start"]
        returning = elapsed >= travel + route["stay"]
        fraction = (1 - (elapsed - travel - route["stay"]) / travel) if returning else elapsed / travel
        t = clamp(fraction, 0.0, 1.0)
        progress = t * t * (3 - 2 * t)
        old_turbulence = self._turbulence(fish, rain) if self.weather_demo else 0.0
        x0, y0 = route["from"]
        dx, dy = route["to"][0] - x0, route["to"][1] - y0
        x, y = x0 + dx * progress, y0 + dy * progress
        fish["speed"] = hypot(fish["x"] - x, fish["y"] - y) / seconds if seconds else 0.0
        fish["x"], fish["y"] = x, y
        turn_rate, _, drag = body.swim_factors(fish["traits"]) if self.weather_demo else (3.8, 1.0, 1.0)
        turn = 0.0
        if fish["speed"] > 0.5:
            desired = atan2(-dy, -dx) if returning else atan2(dy, dx)
            turn = clamp(angle_delta(desired, fish["heading"]), -turn_rate * seconds, turn_rate * seconds)
            fish["heading"] = (fish["heading"] + turn) % (2 * pi)
        fish["tucked"] = t > .96
        fish["hiding"] = route["kind"] == "castle"
        if returning and t == 0:
            fish.pop("shelter")
            fish.pop("tucked", None)
            fish["hiding"] = False
        sheltering = fish.get("tucked") or x < 0 or x > WIDTH
        self._spend_and_eat(fish, seconds, hours, None if sheltering else shark, eating=False, rain=rain,
                            old_turbulence=old_turbulence, turn_effort=abs(turn) / max(seconds, .001), drag=drag,
                            resting=self.weather_demo and fish["speed"] < 3)

    def _rest_step(self, fish, seconds, hours, present, rain):
        x, y = fish["x"], fish["y"]
        now = self.data["motion"]
        surface = self._turbulence(fish, rain)
        if rain > .31:
            fish.pop("perch", None)
        elif "rest_style" not in fish:
            available = [point for point in behavior.PERCHES
                         if not any(other.get("perch") == list(point) for other in present)]
            perch = min(available, key=lambda point: hypot(point[0] - x, point[1] - y), default=None)
            if perch is not None and hypot(perch[0] - x, perch[1] - y) < 78:
                fish["perch"] = list(perch)

        anchor = fish.get("perch")
        heading = fish["heading"]
        turned = 0.0
        if anchor:
            dx, dy = anchor[0] - x, anchor[1] - y
            gap = hypot(dx, dy)
            fish["rest_style"] = "perched" if gap <= 3.5 else "settling"
            pace = min(21, .94 * gap)
            if gap > 3.5:
                turn = angle_delta(atan2(dy, dx), heading)
                turned = clamp(turn, -1.6 * seconds, 1.6 * seconds)
                pace *= max(0, cos(turn - turned))
            fish["speed"] += min(1.0, seconds * 4.5) * (pace - fish["speed"])
            step = min(gap, fish["speed"] * seconds)
            next_x = x + dx * step / max(.001, gap)
            next_y = y + dy * step / max(.001, gap)
        else:
            fish["rest_style"] = "drift"
            drift_x, drift_y = behavior.current(x, y, now, surface)
            fish["speed"] += min(1.0, seconds * 2.7) * (1.7 + 2.3 * surface - fish["speed"])
            next_x = x + seconds * (fish["speed"] * cos(heading) + drift_x)
            next_y = y + seconds * (.38 * fish["speed"] * sin(heading) + drift_y)
        fish["heading"] = (heading + turned) % (2 * pi)
        fish["x"] = clamp(next_x, 10, WIDTH - 10)
        fish["y"] = clamp(next_y, 10, HEIGHT - 10)
        drag = body.swim_factors(fish["traits"])[2]
        self._spend_and_eat(fish, seconds, hours, None, rain=rain, old_turbulence=surface,
                            turn_effort=abs(turned) / max(seconds, .001), drag=drag, resting=True)

    def _swim(self, fish, seconds, hours, present=None, shark=None, *, rain=0.0):
        if present is None:
            present, shark = self._present(), self._active_guest()
        if self.weather_demo and fish["action"] == REST_ACTION:
            self._rest_step(fish, seconds, hours, present, rain)
            return
        edge = 50
        x, y = fish["x"], fish["y"]
        old_turbulence = self._turbulence(fish, rain) if self.weather_demo else 0.0
        dx = cos(fish["direction"]) + 2.1 * (max(0, edge - x) - max(0, x - WIDTH + edge)) / edge
        dy = sin(fish["direction"]) + 2.1 * (max(0, edge - y) - max(0, y - HEIGHT + edge)) / edge
        for other in present:
            if other is fish or other is shark:
                continue
            ox, oy = x - other["x"], y - other["y"]
            squared = ox * ox + oy * oy
            if 0.0 < squared < 26 * 26:
                separation = sqrt(squared)
                push = 1.32 * (1 - separation / 26) / separation
                dx += ox * push
                dy += oy * push
        turn = angle_delta(atan2(dy, dx), fish["heading"])
        turn_rate, cruise, drag = body.swim_factors(fish["traits"]) if self.weather_demo else (3.8, 1.0, 1.0)
        if self.weather_demo and fish["action"] == BURST_ACTION:
            turn_rate *= 1.42
        turned = clamp(turn, -turn_rate * seconds, turn_rate * seconds)
        fish["heading"] = (fish["heading"] + turned) % (2 * pi)
        paces = (30 + 24 * fish["traits"]["curiosity"], 62, 45, 97)
        if self.weather_demo:
            paces = (*paces[:3], 62, 71, 0, 109, clamp(.63 * fish.get("interest_distance", 40), 10, 43))
        pace = paces[fish["action"]]
        if fish["hiding"]:
            pace = 17
        pace *= cruise
        fish["speed"] += min(1, seconds * 5) * (pace - fish["speed"])
        step = fish["speed"] * seconds
        next_x, next_y = x + step * cos(fish["heading"]), y + step * sin(fish["heading"])
        if old_turbulence > 0:
            drift = 12 * old_turbulence * seconds
            now = self.data["motion"]
            next_x += drift * sin(y * 0.046 + now * 2.0)
            next_y += drift * sin(x * 0.053 - now * 2.8)
        fish["x"] = clamp(next_x, 10, WIDTH - 10)
        fish["y"] = clamp(next_y, 10, HEIGHT - 10)
        self._spend_and_eat(fish, seconds, hours, shark, rain=rain, old_turbulence=old_turbulence,
                            turn_effort=abs(turned) / max(seconds, 0.001), drag=drag)

    def _spend_and_eat(self, fish, seconds, hours, shark, *, eating=True, rain=0.0, old_turbulence=0.0,
                       turn_effort=0.0, drag=1.0, resting=False):
        propulsion = 0.000099 * fish["speed"] * drag
        if self.weather_demo:
            propulsion *= 1 + .48 * clamp((fish["speed"] - 66) / 50, 0.0, 1.0)
        cost = (0.0069 + propulsion) * hours
        if self.settings.get("ecosystem"):
            cost *= self.data["habitat"]["metabolism"]
        if not self.weather_demo and fish["action"] == 3 and not fish.get("shelter"):
            cost += 0.0062 * seconds * clamp((fish["speed"] - 60) / 36, 0.0, 1.0)
        fish["energy"] -= cost
        fish["spent"] += cost
        fish["energy_cause"] = "hunger"
        fish["age"] += hours
        if self.weather_demo:
            turbulence = self._turbulence(fish, rain)
            storm_load = 0.029 * turbulence * (0.55 + fish["speed"] / 90) * drag
            storm_work = hours * storm_load
            steering_load = 0.0010 * turn_effort * drag
            work = hours * steering_load + storm_work
            exertion = min(1.0, (propulsion + steering_load + storm_load) / .037)
            last_effort = fish.get("effort", 0.0)
            fish["effort"] = last_effort + min(1.0, seconds * 3) * (exertion - last_effort)
            fatigue_delta = -.14 + .14 * exertion if resting else .018 + .065 * exertion
            fish["fatigue"] = clamp(behavior.fatigue(fish) + seconds * fatigue_delta * (.38 if self.mode == "live" else 1),
                                    0.0, 1.0)
            fish["spent"] += work
            fish["weather_work"] = fish.get("weather_work", 0.0) + storm_work
            if fish["energy"] > 0 and fish["energy"] <= work and turbulence > 0.12:
                fish["energy_cause"] = "exhaustion"
            fish["energy"] -= work
            if fish.get("tucked"):
                fish["fear"] *= max(0.0, 1 - 2 * seconds)
            if self.learning == "dynamic" and rain > 0.08:
                # Credit the local reduction in load due to movement, holding the gust fixed in time.
                relief = clamp((old_turbulence - turbulence) * 5.5 - work * 2.1, -0.25, 0.25)
                adapt(fish["network"], relief)
        risk = self._danger(fish, shark)
        if fish["energy"] > 0 and risk > 0.55:
            strain = (risk - 0.55) * 0.027 * seconds
            fish["energy"] -= strain
            fish["spent"] += strain
            if self.learning != "fixed":
                adapt(fish["network"], -strain * 2)
            if fish["energy"] <= 0:
                fish["energy_cause"] = "exhaustion"
        if eating and 0.0 < fish["energy"] < 0.90 and (self.weather_demo or fish["action"] != 3):
            food = self.data["food"]
            mouth_x, mouth_y = fish["x"], fish["y"]
            if self.weather_demo:
                reach = body.snout_reach(fish)
                mouth_x += reach * cos(fish["heading"])
                mouth_y += .65 * reach * sin(fish["heading"])
            for i, pellet in enumerate(food):
                px, py = mouth_x - pellet["x"], mouth_y - pellet["y"]
                if px * px + py * py < 169:
                    food.pop(i)
                    break
            else:
                if not self.settings.get("ecosystem") or fish["energy"] >= .82:
                    return
                pellet = habitat.graze(self.data["habitat"], mouth_x, mouth_y)
                if pellet is None:
                    return
            if self.weather_demo:
                fish["last_bite"] = {"at": self.data["motion"], "x": pellet["x"], "y": pellet["y"]}
                if "source" in pellet:
                    fish["last_bite"]["source"] = pellet["source"]
            nutrition = {"plankton": .16, "plants": .11}.get(pellet.get("source"), .38)
            gained = min(nutrition, 1.0 - fish["energy"])
            fish["energy"] = min(1.0, fish["energy"] + nutrition)
            fish["meals"] += 1
            if self.learn_places and self.learning != "fixed":
                column = min(2, max(0, int(pellet["x"] * 3 / WIDTH)))
                row = int(pellet["y"] >= HEIGHT / 2)
                observe_place(fish["network"]["place_memory"], row * 3 + column,
                              pellet["x"], pellet["y"], True)
            if risk > 0.12:
                ecosystem.expose(self.data["visitor"], fish, ate=True)
            if self.learning != "fixed":
                adapt(fish["network"], gained)

    def _remove_dead(self):
        survivors = []
        for fish in self.fish:
            if fish["age"] < fish["life"] and fish["energy"] > 0:
                survivors.append(fish)
                continue
            cause = "age" if fish["age"] >= fish["life"] else fish["energy_cause"]
            record = {
                "id": fish["id"], "name": fish["name"], "generation": fish["generation"],
                "at": self.local_time().isoformat(timespec="seconds"), "cause": cause,
                "age": round(fish["age"], 3), "spent": round(fish["spent"], 4), "meals": fish["meals"],
                "network": snapshot(fish["network"]),
                "place_memory": self._place_view(fish),
                "sign_visits": fish.get("sign_memory", {}).get("visits", 0),
                "sign_novelty": round(ecosystem.novelty(fish, self.data["hours"]), 3),
            }
            if self.weather_demo:
                record["weather_work"] = fish.get("weather_work", 0.0)
                record["observations"] = profiles.view(fish)
            self.events.append(("death", record))
            self.data["deaths"] += 1
            self.data["death_causes"][cause] += 1
            self.data["recent_deaths"] = [record, *self.data["recent_deaths"][:7]]
            if fish["id"] == self.data["visitor"]["fish_id"]:
                self._remember(fish)
                self.data["visitor"]["fish_id"] = None
                self._finish_visit()
        self.data["fish"] = survivors

    def local_time(self):
        return datetime.fromtimestamp(self.data["clock"], tz=WARSAW)

    def next_feeding(self):
        now = self.local_time()
        requested = time.fromisoformat(self.settings["feed_at"])
        date = now.date()
        if self.data["last_auto"] is not None and date.isoformat() <= self.data["last_auto"]:
            date = datetime.fromisoformat(self.data["last_auto"]).date() + timedelta(days=1)
        scheduled = datetime.combine(date, requested, WARSAW)
        while datetime.fromtimestamp(scheduled.timestamp(), WARSAW).time() != scheduled.time():
            scheduled += timedelta(minutes=1)
        return scheduled

    def feed(self, automatic):
        local = self.local_time()
        date = local.date().isoformat()
        if automatic:
            last = self.data["last_auto"]
            if last is not None and date <= last:
                return None
            self.data["last_auto"] = date
            self.data["automatic_feeds"] += 1
        present_count = len(self._present())
        amount = ceil(present_count * self.settings["ration"])
        # With fewer crumbs in the same tank, fish have more time to find them.
        food_lifetime = clamp(FOOD_LIFETIME_HOURS * FOOD_REFERENCE_POPULATION / max(1, present_count),
                              FOOD_LIFETIME_HOURS, SPARSE_FOOD_LIFETIME_HOURS)
        random = self.random
        if self.weather_demo:
            portion_base = self.settings["target"] if automatic else present_count
            season = habitat.season_index(self.mode, self.data["hours"], local)
            factor = habitat.ration_factor(self.settings["supply"], season) if automatic else 1
            amount = ceil(portion_base * self.settings["ration"] * factor)
            food_lifetime = 17.0
            weather_seed = self.data["weather"]["seed"]
            # Births and different decisions must not change the falling food in a paired trial.
            ordinal = local.date().toordinal() if automatic else -(self.data["feed_count"] + 1)
            random = weather.food_random(weather_seed, ordinal)
        food = self.data["food"]
        # Repeated manual feeding replaces the oldest portions as the tank fills.
        cap = 4 * MAX_TARGET
        amount = min(amount, cap)
        del food[:max(0, len(food) + amount - cap)]
        for index in range(amount):
            if self.settings["layout"] == "focused":
                x = WIDTH * 0.68 + 154 * (random() - 0.5)
                y = HEIGHT * 0.47 + 146 * (random() - 0.5)
            elif self.settings["layout"] in FEED_STATIONS:
                cx, cy = FEED_STATIONS[self.settings["layout"]]
                x = cx + 76 * (random() - 0.5)
                y = cy + 54 * (random() - 0.5)
            elif self.weather_demo:
                x = WIDTH * (0.08 + 0.84 * random())
                y = HEIGHT * (0.08 + 0.66 * random())
            else:
                x, y = self._position()
            pellet = {"x": x, "y": y, "until": self.data["hours"] + food_lifetime}
            if self.weather_demo:
                pellet["token"] = (self.data["feed_count"] + 1) * cap + index
            food.append(pellet)
        self.data["feed_count"] += 1
        record = {
            "id": self.data["feed_count"], "day": date, "at": local.isoformat(timespec="seconds"),
            "automatic": automatic, "portions": amount,
        }
        self.data["last_feed"] = record
        self.events.append(("feed", record))
        return record

    def set_weather(self, mode):
        if not self.weather_demo or mode not in weather.OPTIONS:
            raise ValueError("Wybierz dostępny tryb pogody.")
        state = self.data["weather"]
        if mode != state["mode"]:
            state.update(mode=mode, changed=self.data["motion"])
        return {"mode": state["mode"]}

    def _turbulence(self, fish, rain):
        level = weather.turbulence(fish["x"], fish["y"], self.data["motion"], rain, HEIGHT, CASTLE_DOOR,
                                   tucked=fish.get("tucked", False))
        if level and self.settings.get("ecosystem"):
            level *= 1 - .65 * habitat.cover(fish["x"], fish["y"])
        return level

    def _grow(self, elapsed, sky, local):
        if "habitat" not in self.data:
            self.data["habitat"] = habitat.initialize()
        season = habitat.season_index(self.mode, self.data["hours"], local)
        hour = sky.get("sky_hour", local.hour + local.minute / 60 + local.second / 3600)
        habitat.advance(self.data["habitat"], elapsed, self.data["motion"], season, hour, sky["cloud"])

    def _habitat_view(self):
        if self.settings.get("ecosystem"):
            return {"habitat": habitat.view(self.data["habitat"])}
        return {}

    def _castle_count(self, *, inside=False):
        return sum(fish.get("shelter", {}).get("kind") == "castle" and (not inside or fish.get("tucked", False))
                   for fish in self.fish)

    def _move_food(self, rain, seconds):
        now = self.data["motion"]
        for pellet in self.data["food"]:
            ux = 13 * self._turbulence(pellet, rain) * sin(pellet["y"] * 0.064 + now * 2.3)
            pellet["x"] = clamp(pellet["x"] + seconds * ux, 10, WIDTH - 10)
            pellet["y"] = min(HEIGHT - 18, pellet["y"] + seconds * 3.2)

    def advance(self, seconds, wall_clock=None):
        if self.mode == "demo":
            hours = seconds * HOURS_PER_DAY / DEMO_DAY_SECONDS
            self.data["clock"] += hours * 3600
        else:
            hours = seconds / 3600
            self.data["clock"] = wall_clock
        self.data["hours"] += hours
        self.data["motion"] += seconds
        local = self.local_time()
        scheduled = self.settings["feed_at"]
        if local.hour * 60 + local.minute >= int(scheduled[:2]) * 60 + int(scheduled[3:]):
            last_automatic = self.data["last_auto"]
            if last_automatic is None or local.date().isoformat() > last_automatic:
                self.feed(automatic=True)
        self.data["food"] = [pellet for pellet in self.data["food"] if pellet["until"] > self.data["hours"]]
        visitor = self.data["visitor"]
        now = self.data["motion"]
        sky_hour = local.hour
        cloud, surface = 0.0, 0.0
        if self.weather_demo:
            sky = weather.forcing(self.data["weather"], now, wall_clock)
            cloud, surface = sky["cloud"], sky["surface"]
            sky_hour = sky.get("sky_hour", sky_hour)
            if self.settings["ecosystem"]:
                self._grow(hours, sky, local)
            self._move_food(surface, seconds)
        if visitor["current"] is None and now >= visitor["next"]:
            if not self._begin_visit():
                visitor["next"] = now + (6 if self.mode == "demo" else 90)
        elif self.weather_demo and visitor["current"]:
            visit = visitor["current"]
            if now - visit["start"] >= visit["duration"]:
                self._finish_visit()
        shark = self._active_guest()
        if shark is not None and ecosystem.place(visitor, shark, now, WIDTH, seconds):
            self._finish_visit()
            shark = None
        if shark is None:
            resting = self._guest()
            if resting is not None:
                resting["age"] += hours
                resting["energy"] += min(0.014 * hours, max(0.0, 0.84 - resting["energy"]))
        present = self._present()
        near = [fish for fish in present if not fish.get("tucked")]
        if self.data["motion"] >= self.data["think_after"]:
            night = ecosystem.night(sky_hour)
            gulls = () if surface > 0.12 else ecosystem.gulls(now, self.mode, sky_hour, WIDTH)
            passing = self._shark_view()
            for fish in near:
                if not fish.get("shelter"):
                    self._think(fish, near, shark, night, gulls, rain=surface, cloud=cloud, passing=passing)
            self.data["think_after"] = self.data["motion"] + 0.14
        if self.weather_demo:
            previous_meals = {fish["id"]: fish["meals"] for fish in self.fish}
        for fish in present:
            if fish is shark:
                self._spend_and_eat(fish, seconds, hours, None)
            elif fish.get("shelter"):
                self._shelter_step(fish, seconds, hours, shark, rain=surface)
            else:
                self._swim(fish, seconds, hours, near, shark, rain=surface)
        if self.weather_demo:
            profiles.observe(self.fish, hours, surface, WIDTH, HEIGHT, weather.DEEP_FRACTION,
                             previous_meals, self.data["motion"])
        self._remove_dead()
        if self.data["hours"] >= self.data["pair_after"]:
            self._reproduce()
            self.data["pair_after"] = self.data["hours"] + 0.9

    def configure(self, settings):
        parsed = parse_settings(settings)
        if self.weather_demo:
            for name in ("supply", "ecosystem"):
                parsed.setdefault(name, self.settings[name])
            if parsed["ecosystem"]:
                self._grow(0, weather.forcing(self.data["weather"], self.data["motion"]), self.local_time())
        elif "ecosystem" in parsed:
            raise ValueError("Ekosystem wymaga trybu pogody.")
        self.data["settings"] = parsed

    def network_view(self, identifier):
        fish = next((agent for agent in self.fish if agent["id"] == identifier), None)
        if fish is None:
            return None
        return {"id": identifier, **snapshot(fish["network"]), "place_memory": self._place_view(fish)}

    @staticmethod
    def _place_view(fish):
        memory = fish["network"]["place_memory"]
        return {"weights": [round(weight, 4) for weight in memory["weights"]],
                "preferred": preferred_place(memory), "recalling": fish.get("recalling", False)}

    def _billboard(self, hour):
        return {"population": len(self.fish), "generation": max((f["generation"] for f in self.fish), default=0),
                "night": ecosystem.night(hour)}

    def _ascii_fish(self):
        # Keep the glyph on the same living fish, including while it shelters.
        return next((fish["id"] for fish in self.fish if fish["sprite"] != "matuzale"), None)

    @staticmethod
    def _locomotion(fish):
        if fish.get("shelter"):
            return None
        if fish["action"] == REST_ACTION:
            return fish.get("rest_style", "drift")
        if fish["action"] == BURST_ACTION:
            return "dart"
        if fish["action"] == INSPECT_ACTION and fish.get("interest_distance", 100) < 33:
            return "watch"
        return None

    def _activity_name(self, fish):
        route = fish.get("shelter")
        if route:
            if route["kind"] != "outside":
                return "Chowa się w zamku"
            if self.weather_demo:
                elapsed = self.data["motion"] - route["start"]
                if elapsed >= route["travel"] + route["stay"]:
                    return "Wraca do kadru"
                if fish.get("tucked"):
                    return "Odpoczywa poza kadrem"
            return "Wypływa poza kadr"
        for key, label in (("hiding", "Kryje się"), ("recalling", "Wraca na żerowisko"),
                           ("watching_shark", "Obserwuje Matuzale"), ("watching_gull", "Obserwuje mewę"),
                           ("watching_sign", "Bada światło")):
            if fish.get(key):
                return label
        action = fish["action"]
        if self.weather_demo:
            if action == REST_ACTION:
                return {"settling": "Osiada przy wieżyczce", "perched": "Odpoczywa przy zamku"}.get(
                    fish.get("rest_style"), "Dryfuje z prądem")
            if action == BURST_ACTION and behavior.startle(fish, self.data["motion"]) > .14:
                return "Płoszy się i zrywa"
            if action == INSPECT_ACTION:
                return behavior.OBSERVATION_LABELS.get(fish.get("interest_target"), "Obserwuje")
        return (WEATHER_ACTIONS if self.weather_demo else ACTIONS)[action]

    def _shark_view(self):
        visit = self.data["visitor"]["current"]
        if not self.weather_demo or visit is None:
            return None
        # Matuzale uses the original swim route as a visitor outside the breeding population.
        pose = {"id": 0, "sprite": "matuzale", "age": 48, "traits": self._founder_traits("matuzale"),
                "action": 0, "hiding": False}
        ecosystem.place({"current": dict(visit)}, pose, self.data["motion"], WIDTH, 0)
        return pose

    def screen(self):
        present = [fish for fish in self._present() if not fish.get("tucked")]
        if shark := self._shark_view():
            present.append(shark)
        local = self.local_time()
        hour = local.hour
        day_hour = hour + local.minute / 60 + (local.second + local.microsecond / 1e6) / 3600
        sky = weather.forcing(self.data["weather"], self.data["motion"]) if self.weather_demo else {}
        hour = sky.get("sky_hour", hour)
        return {
            "hour": hour, "motion": self.data["motion"], "billboard": self._billboard(hour),
            **self._habitat_view(),
            "day_hour": sky.get("sky_hour", day_hour), **({"weather": sky} if sky else {}),
            "gulls": [] if sky.get("surface", 0) > .12 else ecosystem.gulls(self.data["motion"], self.mode, hour, WIDTH),
            "food": [(pellet["x"], pellet["y"]) for pellet in self.data["food"]],
            "fish": [tuple(fish[key] for key in ("id", "sprite", "x", "y", "heading", "age", "traits"))
                     for fish in present],
            "gait": {fish["id"]: (fish["speed"], fish["hiding"]) for fish in present},
            **({"ascii_fish": self._ascii_fish(),
                "locomotion": {fish["id"]: style for fish in present if (style := self._locomotion(fish))},
                "bites": {fish["id"]: fish["last_bite"]["at"] for fish in present if fish.get("last_bite")}}
               if self.weather_demo else {}),
        }

    def view(self):
        cohorts = []
        for key, aggregate in self.data["cohorts"].items():
            count = aggregate["count"]
            cohorts.append({"generation": int(key), "count": count,
                            "neurons": round(aggregate["total_neurons"] / count, 2), **{
                name: round(aggregate[name] / count, 4)
                for name in ("length", "tail", "curiosity", "schooling")
            }})
        cohorts.sort(key=lambda cohort: cohort["generation"])
        present = {fish["id"] for fish in self._present() if not fish.get("tucked")}
        local = self.local_time()
        conditions = None
        sky_hour = local.hour
        if self.weather_demo:
            setting = self.data["weather"]
            sky = weather.forcing(setting, self.data["motion"])
            sky_hour = sky.get("sky_hour", sky_hour)
            conditions = {"mode": setting["mode"], **sky,
                          "deep": sum(fish["y"] >= HEIGHT * weather.DEEP_FRACTION and not fish.get("tucked")
                                      for fish in self.fish), "inside": self._castle_count(inside=True),
                          "capacity": weather.CASTLE_CAPACITY, "learning": self.learning}
        return {
            "mode": self.mode, "clock": local.isoformat(timespec="seconds"),
            **self._habitat_view(),
            **({"weather": conditions, "ascii_fish": self._ascii_fish(), "shark": self._shark_view()}
               if conditions is not None else {}),
            "motion": round(self.data["motion"], 3),
            "billboard": self._billboard(sky_hour),
            "gulls": [] if conditions and conditions["surface"] > .12 else ecosystem.gulls(self.data["motion"], self.mode, sky_hour, WIDTH),
            "next_feed": self.next_feeding().isoformat(timespec="minutes"),
            "hours": round(self.data["hours"], 1), "bounds": list(self.bounds),
            "settings": dict(self.settings), "population": len(self.fish), "present": len(present),
            "births": self.data["births"], "mutants": self.data["mutants"], "rescues": self.data["rescues"],
            "deaths": self.data["deaths"], "death_causes": dict(self.data["death_causes"]),
            "recent_deaths": [{key: value for key, value in item.items() if key != "network"}
                              for item in self.data["recent_deaths"]],
            "visitor": self._visitor_view(),
            "network_growths": self.data["network_growths"], "inherited_learning": self.data["inherited_learning"],
            "nori_founders": self.data["nori_founders"],
            "automatic_feeds": self.data["automatic_feeds"], "last_feed": self.data["last_feed"],
            "cohorts": cohorts, "recent": self.data["recent"],
            "food": [[round(pellet["x"], 1), round(pellet["y"], 1)] for pellet in self.data["food"]],
            "fish": [{
                "id": fish["id"], "generation": fish["generation"],
                "x": round(fish["x"], 2), "y": round(fish["y"], 2), "heading": round(fish["heading"], 3),
                "energy": round(fish["energy"], 3), "age": round(fish["age"], 2),
                "action": self._activity_name(fish), "traits": fish["traits"],
                "speed": round(fish["speed"], 2), "hiding": fish["hiding"], "recalling": fish.get("recalling", False),
                **({"motor": fish["action"], "agility": round(body.agility(fish["traits"]), 3),
                    "locomotion": self._locomotion(fish), "fatigue": round(behavior.fatigue(fish), 3),
                    "shark_familiarity": round(fish.get("shark_familiarity", 0.0), 3),
                    "shark_visits_seen": fish.get("shark_visits_seen", 0),
                    "effort": round(fish.get("effort", 0.0), 3),
                    "last_bite": fish.get("last_bite")} if self.weather_demo else {}),
                "watching_sign": fish.get("watching_sign", False),
                "sign_visits": fish.get("sign_memory", {}).get("visits", 0),
                "sign_novelty": round(ecosystem.novelty(fish, self.data["hours"]), 3),
                "sprite": fish["sprite"], "name": fish["name"],
                "neurons": len(fish["network"]["nodes"]), "links": len(fish["network"]["links"]),
                "learned": learned_edges(fish["network"]), "visible": fish["id"] in present,
                "fear": round(fish["fear"], 3), "spent": round(fish["spent"], 3), "meals": fish["meals"],
            } for fish in self.fish],
        }
