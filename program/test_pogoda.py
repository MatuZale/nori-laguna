"""Regression checks for observed weather, saved fish and feeding contact."""

import json
from pathlib import Path
from random import Random
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic, sleep, time
import unittest
from copy import deepcopy
from unittest.mock import Mock, patch

from akwarium import DEMO_START, Simulation, Store
import body
from model import Aquarium
import network
import panel_hdmi
from panel_hdmi import panel_rows
import stacja
import weather


class HdmiDesktopTests(unittest.TestCase):
    def test_chromium_uses_software_rendering_and_a_temporary_profile(self):
        browser = Mock()
        browser.poll.return_value = None
        stop = Event()

        def launch(args):
            self.assertIn("--disable-gpu", args)
            self.assertNotIn("--kiosk", args)
            self.assertEqual(args[-1], panel_hdmi.URL + "/hdmi")
            profile = next(arg.removeprefix("--user-data-dir=") for arg in args if arg.startswith("--user-data-dir="))
            self.assertTrue(Path(profile).is_dir())
            stop.set()
            return browser

        with patch.object(panel_hdmi.shutil, "which", return_value="chromium"), \
             patch.object(panel_hdmi, "connected", return_value=True), patch.object(panel_hdmi, "urlopen"), \
             patch.object(panel_hdmi.subprocess, "Popen", side_effect=launch) as popen:
            panel_hdmi.desktop(stop)
        args = popen.call_args.args[0]
        profile = next(arg.removeprefix("--user-data-dir=") for arg in args if arg.startswith("--user-data-dir="))
        self.assertFalse(Path(profile).exists())
        browser.terminate.assert_called_once()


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
    def test_weather_fish_learn_to_habituate_to_a_harmless_visit(self):
        for learning in ("dynamic", "fixed"):
            with self.subTest(learning=learning):
                aquarium = Aquarium("live", 7, DEMO_START, weather_demo=True, learning=learning)
                aquarium.request_visit()
                fish = aquarium.fish[0]
                fish.update(x=400, y=182, heading=0, energy=.75)
                approaching = {"x": 385, "y": 182, "heading": 0}
                for _ in range(12):
                    aquarium._think(fish, [fish], None, False, passing=approaching)
                self.assertIn(fish["action"], (3, 4, network.BURST_ACTION))
                pose = aquarium.view()["shark"]
                self.assertEqual(pose["id"], 0)
                self.assertEqual(aquarium.screen()["fish"][-1][1], "matuzale")
                aquarium._finish_visit()
                self.assertEqual(fish["shark_visits_seen"], 1)
                self.assertEqual(bool(fish.get("shark_familiarity")), learning == "dynamic")
                self.assertEqual(len(aquarium.fish), 8)

    def test_upgrade_preserves_learning_and_can_be_repeated(self):
        with patch("model.expand_weather"):
            original = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        data = json.loads(json.dumps(original.data))
        for fish in data["fish"] + data["bank"]:
            for name in body.BODY_TRAITS:
                del fish["traits"][name]
            net = fish["network"]
            del net["nodes"][-3:]
            if "activity" in net:
                del net["activity"][-3:]
            added = len(network.TRAIT_LINKS) + len(network.BEHAVIOR_LINKS)
            for key in ("links", "birth_weights", "trace"):
                if key in net:
                    del net[key][-added:]
            net["links"][0][2] += .1
            if "trace" in net:
                net["trace"][0] = .42
                net["place_memory"]["weights"][0] = .36
        old = deepcopy(data)
        updated = Aquarium("demo", 0, DEMO_START, data, weather_demo=True)
        self.assertEqual(old["random"], updated.data["random"])
        for before, after in zip(old["fish"] + old["bank"], data["fish"] + data["bank"], strict=True):
            previous, expanded = before["network"], after["network"]
            for key in ("nodes", "links", "birth_weights", "activity", "trace"):
                if key in previous:
                    self.assertEqual(expanded[key][:len(previous[key])], previous[key])
            self.assertEqual(expanded.get("place_memory"), previous.get("place_memory"))
            self.assertEqual((len(expanded["nodes"]), len(expanded["links"])), (64, 600))
        self.assertEqual(Aquarium("demo", 0, DEMO_START, deepcopy(data), weather_demo=True).data, data)

    def test_interneurons_influence_motors_and_learn_from_feedback(self):
        tank = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        brain = tank.fish[0]["network"]
        muted = deepcopy(brain)
        for edge in muted["links"]:
            if edge[0] in network.WEATHER_HIDDEN and edge[1] in network.WEATHER_OUTPUTS:
                edge[2] = 0.0
        for _ in range(12):
            for current in (brain, muted):
                network.activate(current, [.6] * len(network.WEATHER_SENSORS), [.15] * len(network.WEATHER_OUTPUTS), 0, 1, 1,
                                 shelter_gate=1, behavior_gates=(1, 1, 1))
        outputs = len(network.WEATHER_OUTPUTS)
        self.assertNotEqual(brain["activity"][:outputs], muted["activity"][:outputs])
        network.adapt(brain, .38)
        self.assertTrue(any(target in network.WEATHER_HIDDEN and weight != baseline
                            for (_, target, weight), baseline in zip(brain["links"], brain["birth_weights"])))

    def test_offspring_preserves_the_budget_through_crossover_and_rewiring(self):
        tank = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        first, second = tank.fish[:2]
        net = first["network"]
        for edge in net["links"]:
            edge[2] += .01
        old_links = [{(a, b): weight for a, b, weight in fish["network"]["links"]} for fish in (first, second)]

        def allocate():
            self.fail("The fixed-size circuit cannot add a neuron")

        rng = Random(31)
        for _ in range(20):
            child, changes, imprints = network.inherit_network(first, second, .5, rng.random, allocate)
            if changes.get("topology"):
                break
        else:
            self.fail("Expected a structural mutation in the seeded offspring")
        topology = changes["topology"]
        edges = {(a, b): weight for a, b, weight in child["links"]}
        self.assertEqual((len(set(child["nodes"])), len(edges), len(child["links"])), (64, 600, 600))
        self.assertEqual(topology["kind"], "rewire")
        self.assertNotIn((topology["old_from"], topology["to"]), edges)
        self.assertIn((topology["from"], topology["to"]), edges)
        self.assertTrue(all(any(edges.get(pair) == weight and rival.get(pair) != weight
                                for pair, weight in parent.items())
                            for parent, rival in (old_links, old_links[::-1])))
        self.assertTrue(imprints)
        self.assertTrue(all(edges[(a, b)] == weight for a, b, _, _, weight in imprints))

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

    def test_rest_saves_energy_and_can_settle_at_the_castle(self):
        aquarium = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        resting = aquarium.fish[0]
        resting.update(x=280, y=218, heading=0, direction=0, energy=.91, action=network.REST_ACTION, speed=0)
        swimming = {**resting, "action": 0}
        for i in range(1, 16):
            aquarium.data["motion"] = i * .1
            aquarium._swim(resting, .1, .1, [resting])
            aquarium._swim(swimming, .1, .1, [swimming])
        self.assertEqual(resting["rest_style"], "perched")
        self.assertLess(resting["speed"], swimming["speed"])
        self.assertLess(resting["spent"], swimming["spent"])
        self.assertEqual(aquarium.screen()["locomotion"][resting["id"]], "perched")

    def test_fish_returns_from_outside_after_loading_a_snapshot(self):
        aquarium = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        fish = aquarium.fish[0]
        fish.update(x=42, y=130, action=network.REST_ACTION)
        aquarium._consider_shelter(fish)
        route = fish["shelter"]
        aquarium.data["motion"] = route["travel"]
        aquarium._shelter_step(fish, .1, .1, None)
        self.assertEqual(aquarium._activity_name(fish), "Odpoczywa poza kadrem")
        self.assertNotIn(fish["id"], (item[0] for item in aquarium.screen()["fish"]))
        state = json.loads(json.dumps(aquarium.data))
        reopened = Aquarium("demo", 31, DEMO_START, state, weather_demo=True)
        fish = reopened.fish[0]
        reopened.data["motion"] += route["travel"] + route["stay"] + .01
        reopened._shelter_step(fish, .1, .1, None)
        self.assertNotIn("shelter", fish)
        self.assertIn(fish["id"], (item[0] for item in reopened.screen()["fish"]))
        self.assertAlmostEqual(fish["x"], 42)

    def test_fast_nearby_fish_interrupts_observation_but_slow_approach_does_not(self):
        aquarium = Aquarium("demo", 31, DEMO_START, weather_demo=True)
        fish, neighbor = aquarium.fish[:2]
        fish.update(x=652, y=137, heading=0, direction=0, energy=.67, action=0)
        fish["traits"]["curiosity"] = .97
        for i in range(10):
            aquarium.data["motion"] = 3 + .2 * i
            aquarium._think(fish, [fish], night=False)
        self.assertEqual(aquarium._activity_name(fish), "Obserwuje bąbelki")
        neighbor.update(x=640, y=137, heading=0, speed=30)
        aquarium._think(fish, [fish, neighbor], night=False)
        self.assertNotIn("spooked_at", fish)
        neighbor["speed"] = 110
        aquarium.data["motion"] += .2
        aquarium._think(fish, [fish, neighbor], night=False)
        self.assertEqual(fish["action"], network.BURST_ACTION)
        self.assertEqual(aquarium._activity_name(fish), "Płoszy się i zrywa")


if __name__ == "__main__":
    unittest.main()
