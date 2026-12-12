"""One cancellable, low-priority comparison. Workers never open the aquarium database."""

from copy import deepcopy
from datetime import datetime
import multiprocessing
import os
from random import Random
import threading
from statistics import mean

from model import Aquarium, DEMO_DAY_SECONDS, HEIGHT, WARSAW
from weather import DEEP_FRACTION

STEP = .1
STEPS = round(DEMO_DAY_SECONDS / STEP)
# Starting after noon would trigger both a catch-up meal and tomorrow's scheduled meal.
START = datetime(2026, 1, 2, tzinfo=WARSAW).timestamp()
WEATHER = ("auto", "clear", "storm", "rain", "snow", "cloudy")


def validate(config):
    if not isinstance(config, dict):
        raise ValueError("Invalid experiment.")
    for key, low, high in (("seed", 0, 4294967295), ("days", 1, 365)):
        if type(config.get(key)) is not int or not low <= config[key] <= high:
            raise ValueError("Invalid seed or duration.")
    if config.get("start") not in ("new", "current"):
        raise ValueError("Invalid starting population.")
    runs = config.get("runs", 1)
    if (type(runs) is not int or runs not in (1, 5, 10) or runs * config["days"] > 365
            or config["seed"] + runs - 1 > 4294967295 or (config["start"] == "current" and runs != 1)):
        raise ValueError("Invalid seed range or more than 365 paired days.")
    for key in ("a", "b"):
        arm = config.get(key)
        if not isinstance(arm, dict) or arm.get("weather") not in WEATHER:
            raise ValueError("Invalid weather.")
        if (type(arm.get("ration")) not in (int, float) or not .5 <= arm["ration"] <= 3
                or type(arm.get("ecosystem")) is not bool):
            raise ValueError("Invalid food or ecosystem settings.")


def branches(config, snapshot):
    start = snapshot or Aquarium("demo", config["seed"], START, weather_demo=True).data
    for name in ("a", "b"):
        data = deepcopy(start)
        # Keep the clock, weights, memory and ancestry. Acceleration is local to the copy.
        data["mode"] = "demo"
        tank = Aquarium("demo", 0, START, data, weather_demo=True, learning=data["weather"]["learning"])
        arm = config[name]
        tank.set_weather(arm["weather"])
        tank.configure({**tank.settings, "supply": "steady", "ration": arm["ration"], "ecosystem": arm["ecosystem"]})
        yield tank


def frame(tank):
    return {"fish": [[f["id"], round(f["x"]), round(f["y"]), round(f["heading"], 2), round(f["age"], 1)]
                     for f in tank.fish if not f.get("tucked")],
            "food": [[round(p["x"]), round(p["y"])] for p in tank.data["food"]],
            **tank._habitat_view()}


def preview(tank):
    return {"frames": [frame(tank)], "traits": {f["id"]: f["traits"] for f in tank.fish}}


def day(tank, stop, record=True):
    """Sample both arms on the same simulation clock, including depleted populations."""
    frames, traits = [], {}
    deep = shoal = samples = fed = meals = 0
    births, deaths = tank.data["births"], tank.data["deaths"]
    for i in range(STEPS + 1):
        if stop.is_set():
            return None
        if i:
            before = {f["id"]: f["meals"] for f in tank.fish}
            tank.advance(STEP)
            for kind, event in tank.events:
                if kind == "feed":
                    fed += event["portions"]
                elif kind == "death":
                    meals += event["meals"] - before[event["id"]]
            tank.events.clear()
            for fish in tank.fish:
                samples += 1
                deep += fish["y"] >= HEIGHT * DEEP_FRACTION and not fish.get("tucked")
                shoal += fish["action"] == 2 and not fish.get("shelter")
                meals += fish["meals"] - before.get(fish["id"], 0)
        if record and i % 5 == 0:
            frames.append(frame(tank))
            for fish in tank.fish:
                traits.setdefault(fish["id"], fish["traits"])
    energy = mean(f["energy"] for f in tank.fish) if tank.fish else None
    result = {"population": len(tank.fish), "generation": max(map(int, tank.data["cohorts"])),
              "births": tank.data["births"] - births, "deaths": tank.data["deaths"] - deaths,
              "pellets": fed, "meals": meals, "energy": round(energy, 4) if energy is not None else None,
              "deep": round(deep / samples, 4) if samples else None,
              "shoal": round(shoal / samples, 4) if samples else None}
    return result, {"frames": frames, "traits": traits}


def aggregate(number, samples):
    """Keep raw pairs for CSV. Only compare metrics observed in both arms of every pair."""
    first = samples[0]
    if len(samples) == 1:
        return {"day": number, **first}
    row = {"day": number, "samples": samples, "a": {}, "b": {}, "intervals": {}}
    # Resample whole seed pairs, never fish or consecutive ticks of the same population.
    rng = Random(947)
    n = len(samples)
    draws = [rng.choices(range(n), k=n) for _ in range(2000)]
    for metric in first["a"]:
        a = [pair["a"][metric] for pair in samples]
        b = [pair["b"][metric] for pair in samples]
        if None in a or None in b:
            row["a"][metric] = row["b"][metric] = None
            continue
        row["a"][metric], row["b"][metric] = mean(a), mean(b)
        delta = [y - x for x, y in zip(a, b)]
        means = sorted(sum(delta[i] for i in draw) / n for draw in draws)
        row["intervals"][metric] = [means[49], means[1949]]
    return row


def _worker(channel, stop, config, snapshot):
    try:
        if hasattr(os, "nice"):
            os.nice(8)
        pairs = [list(branches({**config, "seed": config["seed"] + i}, snapshot))
                 for i in range(config.get("runs", 1))]
        for index in range(config["days"]):
            samples, replay = [], {"day": index + 1}
            for i, pair in enumerate(pairs):
                sample = {}
                for key, tank in zip(("a", "b"), pair):
                    result = day(tank, stop, record=i == 0)
                    if result is None:
                        return
                    sample[key] = result[0]
                    if not i:
                        replay[key] = result[1]
                samples.append(sample)
            channel.send((aggregate(index + 1, samples), replay))
    finally:
        channel.close()


class Laboratory:
    def __init__(self):
        self.lock = threading.Lock()
        self.status = "idle"
        self.thread = None
        self.config = None
        self.history = []
        self.replay = None
        self.version = 0

    def start(self, config, snapshot):
        validate(config)
        with self.lock:
            if self.thread and self.thread.is_alive():
                raise ValueError("An experiment is already running.")
            if config["start"] == "current" and not snapshot:
                raise ValueError("A weather aquarium is required.")
            ctx = multiprocessing.get_context("spawn")
            self.cancel = ctx.Event()
            self.version += 1
            self.config, self.history, self.replay = config, [], None
            self.status = "running"
            self.thread = threading.Thread(target=self._collect, args=(ctx, snapshot), daemon=True)
            self.thread.start()

    def _collect(self, ctx, snapshot):
        recv, send = ctx.Pipe(duplex=False)
        process = ctx.Process(target=_worker, args=(send, self.cancel, self.config, snapshot), daemon=True)
        status = "failed"
        try:
            process.start()
            send.close()
            while True:
                try:
                    row, replay = recv.recv()
                except EOFError:
                    break
                with self.lock:
                    self.history.append(row)
                    self.replay = replay
            process.join()
            if process.exitcode == 0:
                status = "complete" if len(self.history) == self.config["days"] else "stopped"
        finally:
            recv.close()
            send.close()
            with self.lock:
                self.status = status

    def stop(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                self.cancel.set()

    def view(self, replay=False):
        with self.lock:
            return {"status": self.status, "config": self.config, "version": self.version,
                    "history": list(self.history), **({"replay": self.replay} if replay else {})}

    def close(self):
        self.stop()
        if self.thread:
            self.thread.join(timeout=3)
