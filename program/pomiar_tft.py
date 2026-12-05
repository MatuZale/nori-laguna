import argparse
import json
from pathlib import Path
from statistics import median, quantiles
from time import perf_counter_ns

import numpy as np
from PIL import Image

from akwarium import DEMO_START
from model import Aquarium, DEFAULTS
from network import learned_edges
import tft


class Pin:
    def __init__(self, value=True):
        self.value = value

    def on(self):
        self.value = True

    def off(self):
        self.value = False


class Wire:
    def __init__(self, chip, dc):
        self.chip, self.dc = chip, dc
        self.messages = []

    def writebytes2(self, data):
        assert self.chip.value is False
        self.messages.append((self.dc.value, bytes(data)))


def test_spi():
    color_chart = Image.new("RGB", (3, 1))
    color_chart.putdata([(255, 0, 0), (0, 255, 0), (0, 0, 255)])
    assert tft.rgb565(color_chart).tobytes() == b"\xf8\x00\x07\xe0\x00\x1f"
    chip, dc, reset, light = Pin(), Pin(), Pin(), Pin()
    wire = Wire(chip, dc)
    display = tft.Shield(wire, chip, dc, reset, light)
    delay = tft.sleep
    try:
        tft.sleep = lambda _: None
        display.initialize(True)
    finally:
        tft.sleep = delay
    assert chip.value and reset.value and light.value == 0
    command = wire.messages.index((False, b"\x00\x36"))
    assert wire.messages[command + 1] == (True, b"\x00\xa8")
    wire.messages.clear()
    frame = np.zeros((320, 480), dtype=">u2")
    frame[7:9, 253:258] = 0xF800
    display.rectangle((253, 7, 258, 9), frame)
    assert wire.messages == [
        (False, b"\x00\x2a"), (True, b"\x00\x00\x00\xfd\x00\x01\x00\x01"),
        (False, b"\x00\x2b"), (True, b"\x00\x00\x00\x07\x00\x00\x00\x08"),
        (False, b"\x00\x2c"), (True, b"\xf8\x00" * 10),
    ]
    assert chip.value
    wire.messages.clear()
    world = Aquarium("live", 2, DEMO_START)
    scene = tft.Scene()
    state = world.screen()
    color = tft.refresh_frame(display, scene, state, None)
    assert sum(len(data) for _, data in wire.messages) == tft.wire_bytes([tft.FULL])
    wire.messages.clear()
    new_color = tft.refresh_frame(display, scene, state, color)
    assert not wire.messages and np.array_equal(new_color, color)


def test_online_learning():
    world = Aquarium("demo", 54027, DEMO_START)
    fish = world.fish[0]
    fish["network"]["trace"] = [0.55] * len(fish["network"]["links"])
    fish["action"] = 1
    pellet = {"x": 180, "y": 83}
    world._continuous_feedback(fish, pellet, 0.54, 0.64)
    assert learned_edges(fish["network"]) == 0
    original = fish["network"]["links"][0][2]
    world._continuous_feedback(fish, pellet, 0.60, 0.64)
    after_approach = fish["network"]["links"][0][2]
    world._continuous_feedback(fish, pellet, 0.54, 0.64)
    assert fish["network"]["links"][0][2] < after_approach and after_approach > original
    # Even a highly reinforced feeding output must yield when the fish is full.
    fish["energy"] = 0.98
    fish["action"] = 1
    world._think(fish)
    assert fish["action"] != 1


def sample_frames(n, count, preview=None):
    tank = Aquarium("live", 54027, DEMO_START)
    tank.configure({**DEFAULTS, "target": 32})
    while len(tank.fish) < n:
        first, second = tank.data["bank"][:2]
        tank._hatch(first, second, "bank", tank._position())
    tank.feed(automatic=False)
    scene = tft.Scene()
    raw, cpu = [], []
    for index in range(count + 1):
        tank.advance(0.1, DEMO_START + index * 0.1)
        before = perf_counter_ns()
        frame = scene.render(tank.screen())
        raw.append(tft.rgb565(frame))
        cpu.append((perf_counter_ns() - before) / 1_000_000)
        if preview is not None and n == 4 and index == 0:
            frame.save(preview)
    return raw, cpu[12:]


def summarize_tiles(frames, tile):
    mirror = frames[0].copy()
    payloads, windows, timings = [], [], []
    for previous, actual in zip(frames, frames[1:]):
        before = perf_counter_ns()
        boxes = tft.dirty_boxes(previous, actual, tile)
        enc = sum(len(actual[y0:y1, x0:x1].tobytes()) for x0, y0, x1, y1 in boxes)
        timings.append((perf_counter_ns() - before) / 1_000_000)
        byte_count = tft.wire_bytes(boxes)
        assert byte_count == enc + len(boxes) * tft.WINDOW_BYTES
        for x0, y0, x1, y1 in boxes:
            mirror[y0:y1, x0:x1] = actual[y0:y1, x0:x1]
        assert np.array_equal(mirror, actual), "Pominięty piksel na ekranie"
        payloads.append(byte_count)
        windows.append(len(boxes))
    return {"B_p50": median(payloads), "B_p95": round(quantiles(payloads, n=20)[-1]),
            "prostokaty_p50": median(windows), "plan_i_bufor_ms_p95": round(quantiles(timings, n=20)[-1], 3)}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--klatki", type=int, default=160)
    parser.add_argument("--podglad", type=Path, help="Zapis pierwszej klatki do PNG.")
    args = parser.parse_args()
    if args.klatki < 24:
        parser.error("Do pomiaru 95. percentyla potrzeba tutaj przynajmniej 24 klatek.")
    test_spi()
    test_online_learning()
    results = {}
    for n in (4, 22, 36):
        frames, cpu = sample_frames(n, args.klatki, args.podglad)
        results[n] = {"render_i_RGB565_ms_p95": round(quantiles(cpu, n=20)[-1], 3),
                      "kafelki": {f"{w}x{h}": summarize_tiles(frames, (w, h))
                                  for w, h in ((16, 8), (24, 16), (32, 16), (48, 20))}}
    print(json.dumps({"klatki_na_populacje": args.klatki,
                      "pelna_klatka_wlacznie_z_poleceniami_B": tft.wire_bytes([tft.FULL]),
                      "SPI_zegar_Hz": 8_000_000, "populacje": results}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
