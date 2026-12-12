"""Regression cases for measured behaviour, food competition, paired runs and read-only views."""

from copy import deepcopy
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from types import SimpleNamespace
import unittest

from akwarium import DEMO_START, Simulation, Store
import habitat
import laboratory
from model import Aquarium
import profiles
import watch


def lagoon():
    return Aquarium("demo", 947, DEMO_START, weather_demo=True)


def comparison():
    arm = dict(weather="auto", ration=1.8, ecosystem=True)
    return dict(seed=947, start="new", days=2, a=arm, b=dict(arm))


class Profiles(unittest.TestCase):
    def test_synchronous_first_day_and_archive(self):
        tank = lagoon()
        for _ in range(256):
            tank.advance(.1)
        child = next(f for f in tank.fish if f["id"] == 13)
        self.assertEqual(child["first_day"]["ids"], [13, 8, 2])
        rows = profiles.view(child)["day"]
        self.assertEqual([r["hours"] for r in rows], [24] * 3)
        self.assertEqual([r["samples"] for r in rows], [220] * 3)
        self.assertAlmostEqual(rows[0]["shoal"], 218 / 220, places=5)
        self.assertEqual(rows[1]["with_young"], 0)
        self.assertAlmostEqual(rows[2]["with_young"], 152 / 220, places=5)
        tank.advance(.1)
        self.assertEqual(rows, profiles.view(child)["day"])
        self.assertGreater(profiles.view(child)["life"]["hours"], 24)
        with TemporaryDirectory() as folder:
            store = Store(Path(folder) / "tank.db")
            try:
                store.save(tank)
                sim = Simulation(tank, store)
                self.assertEqual([f["id"] for f in sim.birth(13)["family"]], [8, 2])
                child["age"] = child["life"]
                tank._remove_dead()
                self.assertEqual(sim.birth(13)["death"]["observations"]["day"], rows)
                store.save(tank)
                self.assertEqual(store.birth(13)["death"]["observations"]["day"], rows)
                self.assertTrue(store.csv(english=True).decode("utf-8-sig").startswith("fish;parent_a;"))
                self.assertTrue(store.csv().decode("utf-8-sig").startswith("ryba;rodzic_a;"))
            finally:
                store.close()

    def test_legacy_save_has_no_fabricated_past(self):
        data = lagoon().data
        del data["settings"]["ecosystem"], data["settings"]["supply"]
        tank = Aquarium("demo", 0, DEMO_START, data, weather_demo=True)
        self.assertFalse(tank.settings["ecosystem"])
        self.assertEqual(tank.settings["supply"], "steady")
        self.assertIsNone(profiles.view(tank.fish[0])["life"])
        tank.advance(.1)
        view = profiles.view(tank.fish[0])
        self.assertIsNone(view["day"])
        self.assertEqual(view["life"]["samples"], 1)
        self.assertEqual(view["life"]["habit"], "observing")

    def test_rough_water_counts_complete_visible_windows(self):
        fish = lagoon().fish[0]
        for now, surface, y in ((0, 0, 35), (1, .6, 40), (3, .7, 45), (4, .8, 100)):
            fish["y"] = y
            profiles.observe([fish], .1, surface, 720, 330, .67, {fish["id"]: 0}, now)
        life = profiles.view(fish)["life"]
        self.assertEqual((life["descents"], life["fronts"]), (1, 1))
        self.assertEqual(life["zones"], [1, 0, 0])


class Habitat(unittest.TestCase):
    def test_depletion_light_cover_and_temperature(self):
        state = habitat.initialize()
        x, y = habitat.ROOTS[0]
        self.assertEqual(habitat.graze(state, x, y)["source"], "plants")
        self.assertIsNone(habitat.graze(state, x, y))
        habitat.advance(state, 24, 0, 0, 0, 0)
        self.assertIsNone(habitat.graze(state, x, y))
        winter = state["metabolism"]
        habitat.advance(state, 24, 0, 2, 12, 0)
        self.assertGreater(state["metabolism"], winter)
        self.assertEqual(state["patches"][0]["stock"], 4)
        self.assertEqual(habitat.cover(x, y), 1)
        self.assertEqual(habitat.cover(x, 30), 0)
        self.assertEqual(habitat.season_index("demo", 120, None), 1)

    def test_auto_manual_and_cap(self):
        tank = lagoon()
        tank.configure({**tank.settings, "supply": "scarce"})
        self.assertEqual(tank.feed(True)["portions"], 17)
        self.assertIsNone(tank.feed(True))
        self.assertEqual(tank.feed(False)["portions"], 15)
        self.assertEqual(habitat.ration_factor("seasonal", 2), 1.3)
        tank = lagoon()
        tank.configure({**tank.settings, "supply": "abundant", "target": 32, "ration": 3})
        self.assertEqual(tank.feed(True)["portions"], 128)
        tank.feed(False)
        self.assertEqual(len(tank.data["food"]), 128)

    def test_bad_setting_and_toggle_preserve_state(self):
        tank = lagoon()
        tank.configure({**tank.settings, "ecosystem": True})
        tank.advance(.1)
        saved = deepcopy(tank.data)
        with self.assertRaises(ValueError):
            tank.configure({**tank.settings, "ecosystem": "false"})
        self.assertEqual(tank.data, saved)
        tank.configure({**tank.settings, "ecosystem": False})
        tank.advance(.1)
        self.assertNotIn("habitat", tank.view())
        self.assertEqual(tank.data["habitat"], saved["habitat"])


class Lab(unittest.TestCase):
    def test_paired_runs_and_one_meal_per_day(self):
        config = comparison()
        a, b = laboratory.branches(config, None)
        stop = Event()
        first = laboratory.day(a, stop)
        self.assertEqual(first, laboratory.day(b, stop))
        self.assertEqual(len(first[1]["frames"]), 45)
        self.assertEqual(first[0]["pellets"], 33)
        self.assertEqual(laboratory.day(a, stop)[0]["pellets"], 33)
        config["b"]["ration"] = .5
        _, b = laboratory.branches(config, None)
        self.assertEqual(laboratory.day(b, stop)[0]["pellets"], 9)
        stop.set()
        self.assertIsNone(laboratory.day(b, stop))

    def test_branches_isolated_and_validated(self):
        snapshot = lagoon().data
        before = deepcopy(snapshot)
        config = {**comparison(), "start": "current"}
        a, b = laboratory.branches(config, snapshot)
        a.advance(.1)
        self.assertEqual(before, snapshot)
        self.assertEqual(b.fish, before["fish"])
        for bad in (dict(runs=5), dict(seed=True), dict(days=366), dict(b={}), dict(start="new", runs=10, days=37)):
            with self.assertRaises(ValueError):
                laboratory.validate({**config, **bad})

    def test_paired_interval_is_based_on_seed_differences(self):
        pairs = [{"a": {"energy": i, "deep": None}, "b": {"energy": i + 2, "deep": .5}}
                 for i in range(5)]
        row = laboratory.aggregate(1, pairs)
        self.assertEqual(row["a"]["energy"], 2)
        self.assertEqual(row["intervals"]["energy"], [2, 2])
        self.assertNotIn("deep", row["intervals"])
        self.assertIsNone(row["b"]["deep"])


class Observer(unittest.TestCase):
    def test_public_fields(self):
        state = lagoon().view()
        state["fish"][0]["visible"] = False
        state["network"] = {"weights": []}
        frame = watch.public_state(state)
        self.assertFalse(set(frame) & {"network", "settings", "visitor", "recent"})
        self.assertNotIn(state["fish"][0]["id"], [fish["id"] for fish in frame["fish"]])
        self.assertTrue(all(set(fish) <= set(watch.FIELDS) for fish in frame["fish"]))

    def test_gate_and_routes_without_network(self):
        # Exercise the real handler with an in-memory client connection.
        server = SimpleNamespace(owner="owner", source=lambda: {"motion": 42})
        def request(method, url, user="owner"):
            raw = f"{method} {url} HTTP/1.0\r\nTailscale-User-Login: {user}\r\n\r\n".encode()
            output = BytesIO()
            client = SimpleNamespace(makefile=lambda *args: BytesIO(raw), sendall=output.write,
                                     settimeout=lambda timeout: None)
            watch.Viewer(client, ("127.0.0.1", 0), server)
            return output.getvalue().split()[1]
        self.assertEqual(request("GET", "/api/state", "other"), b"403")
        self.assertEqual(request("GET", "/api/state?fish=1"), b"200")
        self.assertEqual(request("GET", "/api/birth?id=1"), b"404")
        self.assertEqual(request("GET", "/lab"), b"404")
        self.assertEqual(request("POST", "/api/feed"), b"405")
        def unavailable():
            raise OSError()
        server.source = unavailable
        self.assertEqual(request("GET", "/api/state"), b"503")
