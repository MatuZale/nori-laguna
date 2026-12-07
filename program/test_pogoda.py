"""Regression checks for observed weather, saved fish and feeding contact."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep, time
import unittest
from copy import deepcopy
from unittest.mock import patch

from akwarium import DEMO_START, Simulation, Store
import body
from model import Aquarium
import network
from panel_hdmi import panel_rows
import stacja
import weather


class StationTests(unittest.TestCase):
    def test_only_present_weather_reaches_the_water(self):
        metar = {"icaoId": "EPGD", "obsTime": DEMO_START, "wspd": 14, "cover": "BKN",
                 "rawOb": "METAR EPGD 021600Z 26014KT BKN020 TEMPO +TSRA"}
        windy = stacja.decode(metar)
        self.assertEqual((windy["phase"], windy["rain"], windy["thunder"]), ("broken", 0, False))
        self.assertGreater(windy["surface"], 0)
        for wx, phase, drops, flakes, thunder in (
            ("+RA", "rain", True, False, False), ("TS", "storm", False, False, True),
            ("VCTS", "near_storm", False, False, True), ("-SN", "snow", False, True, False),
            ("-DZ BR", "drizzle", True, False, False), ("RASN", "sleet", True, True, False),
            ("-FZRA", "freezing_rain", True, False, False), ("BLSN", "blowing_snow", False, False, False),
        ):
            with self.subTest(wx=wx):
                result = stacja.decode({**metar, "wxString": wx})
                self.assertEqual((result["phase"], bool(result["rain"]), bool(result["snow"]), result["thunder"]),
                                 (phase, drops, flakes, thunder))

    def test_cache_expires_by_observation_time(self):
        report = stacja.decode({"icaoId": "EPGD", "obsTime": DEMO_START, "wxString": "SN", "temp": -1})
        settings = {"mode": "station", "observation": report, "seed": 31, "changed": 0.0}
        expiry = DEMO_START + stacja.MAX_AGE
        sky = weather.forcing(settings, 0, expiry)
        self.assertTrue(sky["station"]["fresh"])
        self.assertEqual(sky["phase"], "snow")
        auto = {**settings, "mode": "auto"}
        phases = set()
        for motion in range(86):
            sky = weather.forcing(settings, motion, expiry + 1)
            self.assertFalse(sky["station"]["fresh"])
            self.assertEqual(sky["station"]["at"], report["at"])
            self.assertIsNone(sky["station"]["temp"])
            phases.add(sky["phase"])
            self.assertEqual({key: value for key, value in sky.items() if key not in ("station", "sky_hour")},
                             weather.forcing(auto, motion))
        self.assertEqual(phases, {"clear", "cloudy", "storm"})
        self.assertEqual(settings["mode"], "station")
        sky = weather.forcing({**settings, "observation": None}, 30, expiry + 1)
        self.assertEqual(sky["phase"], "storm")
        self.assertIsNone(sky["station"]["at"])

    def test_station_worker_recovers_after_a_failed_request(self):
        now = time()
        report = {"icaoId": "EPGD", "wxString": "SN", "cover": "OVC", "wspd": 6, "temp": -1}
        previous = stacja.decode({**report, "obsTime": now - stacja.MAX_AGE - 1})
        fresh = stacja.decode({**report, "obsTime": now})
        allow_recovery = Event()
        failed_once = Event()

        def fetch():
            if not failed_once.is_set():
                failed_once.set()
                raise OSError("offline")
            allow_recovery.wait(4)
            return fresh

        def wait_until(predicate):
            deadline = monotonic() + 4
            while not predicate() and monotonic() < deadline:
                sleep(.01)
            self.assertTrue(predicate())

        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "station.sqlite3")
            tank = Aquarium("live", 31, now, weather_demo=True)
            tank.set_weather("station")
            tank.data["weather"]["observation"] = previous
            sim = Simulation(tank, store)
            with patch.object(stacja, "fetch", fetch), patch.object(stacja, "RETRY", .01):
                try:
                    sim.start()
                    wait_until(lambda: sim.view()["weather"]["station"]["retrying"])
                    offline = sim.view()
                    self.assertFalse(offline["weather"]["station"]["fresh"])
                    self.assertIn("Źródło pogody", dict(panel_rows(offline)))
                    self.assertFalse(sim.screen()["weather"]["station"]["fresh"])
                    allow_recovery.set()
                    wait_until(lambda: sim.view()["weather"]["station"]["fresh"])
                    online = sim.view()
                    self.assertEqual(online["weather"]["mode"], "station")
                    self.assertEqual(online["weather"]["phase"], "snow")
                    self.assertIsNotNone(dict(panel_rows(online)).get("Temperatura / wiatr"))
                    self.assertEqual(sim.screen()["weather"]["phase"], "snow")
                finally:
                    allow_recovery.set()
                    sim.close()
                    store.close()

    def test_snow_can_be_previewed_without_a_station(self):
        tank = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        tank.set_weather("snow")
        for _ in range(30):
            tank.advance(.1)
        sky = tank.screen()["weather"]
        self.assertEqual((sky["phase"], sky["rain"], sky["thunder"]), ("snow", 0, False))
        self.assertGreater(sky["snow"], 0)
        self.assertGreater(sky["surface"], 0)


class FishTests(unittest.TestCase):
    def test_upgrade_preserves_learning_and_can_be_repeated(self):
        original = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        data = json.loads(json.dumps(original.data))
        for fish in data["fish"] + data["bank"]:
            for name in body.BODY_TRAITS:
                del fish["traits"][name]
            net = fish["network"]
            for key in ("links", "birth_weights", "trace"):
                if key in net:
                    del net[key][-len(network.TRAIT_LINKS):]
            net["links"][0][2] += .1
        old = deepcopy(data)
        updated = Aquarium("demo", 0, DEMO_START, data, weather_demo=True)
        self.assertEqual(old["random"], updated.data["random"])
        for before, after in zip(old["fish"] + old["bank"], data["fish"] + data["bank"], strict=True):
            previous = before["network"]["links"]
            self.assertEqual(after["network"]["links"][:len(previous)], previous)
            self.assertEqual(len(after["network"]["links"]), len(previous) + len(network.TRAIT_LINKS))
        self.assertEqual(Aquarium("demo", 0, DEMO_START, deepcopy(data), weather_demo=True).data, data)

    def test_meal_event_requires_a_pellet_at_the_mouth(self):
        aquarium = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        fish = aquarium.fish[0]
        fish.update(x=350, y=160, heading=0, energy=.55, age=40)
        reach = body.snout_reach(fish)
        aquarium.data["food"] = [{"x": 350 - reach, "y": 160, "until": 10}]
        aquarium._spend_and_eat(fish, .1, .02, None)
        self.assertNotIn("last_bite", fish)
        aquarium.data["food"].append({"x": 350 + reach, "y": 160, "until": 10})
        aquarium._spend_and_eat(fish, .1, .02, None)
        self.assertEqual(fish["last_bite"], {"at": aquarium.data["motion"], "x": 350 + reach, "y": 160})
        self.assertEqual((fish["meals"], len(aquarium.data["food"])), (1, 1))


if __name__ == "__main__":
    unittest.main()
