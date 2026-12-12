"""Render Nori directly to the Waveshare Arduino TFT shield from Raspberry Pi SPI0."""

from contextlib import ExitStack, contextmanager
from functools import lru_cache
import json
import os
from math import atan2, cos, pi, sin
from pathlib import Path
from struct import pack
from threading import Event, Thread
from time import monotonic, sleep

import numpy as np
from PIL import Image, ImageDraw, ImageEnhance

from model import HEIGHT, WIDTH
from swiatlo import LagoonLight, draw_gulls


LCD_WIDTH, LCD_HEIGHT = 480, 320
FULL = (0, 0, LCD_WIDTH, LCD_HEIGHT)
WINDOW_BYTES = 22
ART = Path(__file__).resolve().parent / "web"
DEFAULT_TILE = (16, 8)
NIGHT_TONES = [[round(value * (scale + glow * extra))
                for scale, extra in ((.30, .10), (.37, .073), (.44, .029)) for value in range(256)]
               for glow in range(5)]

# Initialization from the Nori 3.2 Uno firmware, based on Waveshare_ILI9486.
# See THIRD_PARTY_NOTICES.md for hardware-driver attribution and MIT license.
INIT = (
    (0xC0, 0x19, 0x1A), (0xC1, 0x45, 0x00), (0xC2, 0x33), (0xC5, 0x00, 0x28),
    (0xB1, 0xA0, 0x11), (0xB4, 0x02), (0xB6, 0x00, 0x42, 0x3B),
    (0xE0, 0x1F, 0x25, 0x22, 0x0B, 0x06, 0x0A, 0x4E, 0xC6, 0x39, 0, 0, 0, 0, 0, 0),
    (0xE1, 0x1F, 0x3F, 0x3F, 0x0F, 0x1F, 0x0F, 0x46, 0x49, 0x31, 0x05, 0x09, 0x03, 0x1C, 0x1A, 0),
    (0x3A, 0x55), (0xB6, 0x00, 0x22),
)


def box(bounds):
    x, y, w, h = bounds
    return x, y, x + w, y + h


def world_x(x):
    return round(x * LCD_WIDTH / WIDTH)


def world_y(y):
    return round((27 + y * 0.79) * LCD_HEIGHT / HEIGHT)


def moonlit(image, glow=0):
    if image.mode == "RGBA":
        result = image.convert("RGB").point(NIGHT_TONES[glow])
        result.putalpha(image.getchannel("A"))
        return result
    return image.point(NIGHT_TONES[glow])


class CounterSign:
    def __init__(self, art, layout):
        self.layout = layout
        self.position = layout["x"], layout["y"]
        w, h = layout["w"], layout["h"]
        digits = self.digits = layout["digits"]
        dw, dh = digits["w"], digits["h"]
        with Image.open(art / "laguna-tablica.png") as atlas:
            self.plates = [atlas.crop((0, i * h, w, (i + 1) * h)).convert("RGBA") for i in (0, 1)]
            if os.environ.get("NORI_LANG") != "pl" and layout.get("english"):
                for night, plate in enumerate(self.plates):
                    draw = ImageDraw.Draw(plate)
                    draw.rectangle((6, 4, 62, 10), fill="#194d43" if night else "#244144")
                    for i, row in enumerate(layout["english"]):
                        for j, bit in enumerate(row):
                            if bit == "1":
                                draw.point((10 + j, 5 + i), fill="#acf7cc" if night else "#bfccb3")
            self.glyphs = []
            for i in (0, 1):
                top = digits["row"] + i * dh
                self.glyphs.append([atlas.crop((k * dw, top, (k+1) * dw, top + dh)).convert("RGBA")
                                    for k in range(11)])

    @lru_cache(maxsize=32)
    def face(self, population, generation, night):
        plate = self.plates[night].copy()
        for value, center in zip((population, generation), self.digits["center"]):
            characters = str(value) if value <= 9999999 else "9999999+"
            compact = len(characters) > 4
            width = self.digits["w"] // 2 if compact else self.digits["w"]
            gap = 1 if compact else self.digits["gap"]
            start = center - (len(characters) * (width + gap) - gap) // 2
            for index, char in enumerate(characters):
                digit = self.glyphs[night][10 if char == "+" else int(char)]
                if compact:
                    digit = digit.resize((width, digit.height), Image.Resampling.NEAREST)
                plate.paste(digit, (start + index * (width + gap), self.digits["y"]), digit)
        return plate


class Scene:
    def __init__(self, art=ART):
        self.trait_atlas_path = art / "ryby-tft.png"
        self.trait_atlas = None
        self.detail_motion = {}
        manifest = json.loads((art / "nori.json").read_text(encoding="utf-8"))
        with Image.open(art / "nori.png") as sheet:
            self.background = sheet.crop(box(manifest["scene"])).convert("RGB")
            self.fish = {
                name: {side: [sheet.crop(box(bounds)).convert("RGBA") for bounds in meta[side]]
                       for side in ("lewo", "prawo")}
                for name, meta in manifest["fish"].items()
            }
            self.snail = {
                side: [sheet.crop(box(bounds)).convert("RGBA") for bounds in manifest["snail"][side]]
                for side in ("lewo", "prawo")
            }
        self.baselines = {name: meta["traits"] for name, meta in manifest["fish"].items()}
        self.patches = []
        self.castle_front = None
        self.sign = None
        self.light = None
        self.ascii_sprite = None
        if (art / "laguna.json").is_file():
            # The original walls occlude a fish taking shelter. Keep the arch open.
            bounds = (174, 207, 330, 303)
            masonry = np.asarray(self.background.crop(bounds))
            solid = np.zeros(masonry.shape[:2], dtype=bool)
            for stone in ((16, 44, 57), (33, 73, 82), (8, 28, 33)):
                solid |= (masonry == stone).all(axis=2)
            with Image.open(art / "laguna.png") as backdrop:
                self.background = backdrop.convert("RGB")
            self.castle_front = self.background.crop(bounds)
            self.castle_front.putalpha(Image.fromarray(solid).convert("L"))
            self.castle_front = (self.castle_front, moonlit(self.castle_front))
            detail = json.loads((art / "laguna.json").read_text(encoding="utf-8"))
            if rows := detail.get("ascii_fish", {}).get("pixels"):
                self.ascii_sprite = Image.new("RGBA", (len(rows[0]), len(rows)))
                self.ascii_sprite.putdata([{"0": (0, 0, 0, 0), "1": (160, 246, 220, 255), "2": (255, 232, 161, 255)}[pixel]
                                           for row in rows for pixel in row])
            if "light" in detail:
                self.light = LagoonLight(detail["light"], LCD_WIDTH, art / "laguna-promienie.png")
                self.background = self.light.background(self.background)
            if "sign" in detail:
                self.sign = CounterSign(art, detail["sign"])
            with Image.open(art / "laguna-ruch.png") as atlas:
                for patch in detail["patches"]:
                    w, h, row = patch["w"], patch["h"], patch["row"]
                    strip = [atlas.crop((i * w, row, (i + 1) * w, row + h)).convert("RGBA")
                             for i in range(detail["frames"])]
                    self.patches.append(((patch["x"], patch["y"]), patch["period"], patch["phase"],
                                         (strip, [moonlit(cell) for cell in strip])))
        self.night_background = moonlit(self.background)
        if self.sign:
            # Small pool of reflected light immediately around the night board.
            field = np.array(self.night_background)
            y, x = np.mgrid[:LCD_HEIGHT, :LCD_WIDTH]
            px, py = self.sign.position
            glow = np.exp(-2 * ((x-px-35)**2 / 43**2 + (y-py-13)**2 / 27**2))
            color = np.uint8(field + glow[:, :, None] * np.array((16, 24, 14)))
            self.night_background = Image.fromarray(color)
        self.night_snail = {side: [moonlit(cell) for cell in strip] for side, strip in self.snail.items()}
        self.last_motion = None
        self.strokes = {}
        self.headings = {}

    @lru_cache(maxsize=384)
    def _sprite(self, name, side, index, w, h, tail_width, shift, saturation):
        sprite = self.fish[name][side][index]
        if shift or saturation != 100:
            rgb = sprite.convert("RGB")
            if shift:
                hue, sat, val = rgb.convert("HSV").split()
                hue = hue.point([(value + shift) % 256 for value in range(256)])
                rgb = Image.merge("HSV", (hue, sat, val)).convert("RGB")
            if saturation != 100:
                rgb = ImageEnhance.Color(rgb).enhance(saturation / 100)
            rgb.putalpha(sprite.getchannel("A"))
            sprite = rgb
        source_tail = max(1, round(sprite.width * 0.29))
        left = side == "prawo"
        split = source_tail if left else sprite.width - source_tail
        left_width = tail_width if left else w - tail_width
        if w == sprite.width and h == sprite.height and left_width == split:
            return sprite
        combined = Image.new("RGBA", (w, h))
        combined.paste(sprite.crop((0, 0, split, sprite.height)).resize((left_width, h), Image.Resampling.NEAREST))
        combined.paste(sprite.crop((split, 0, sprite.width, sprite.height)).resize((w - left_width, h), Image.Resampling.NEAREST),
                       (left_width, 0))
        return combined

    @lru_cache(maxsize=384)
    def _posed_sprite(self, name, side, index, w, h, tail, shift, saturation, tilt, illumination):
        sprite = self._sprite(name, side, index, w, h, tail, shift, saturation)
        if illumination is not None:
            sprite = moonlit(sprite, illumination)
        return sprite.rotate(tilt, resample=Image.Resampling.NEAREST, expand=True) if tilt else sprite

    @lru_cache(maxsize=384)
    def trait_tile(self, row, column, hue):
        if self.trait_atlas is None:
            with Image.open(self.trait_atlas_path) as atlas:
                self.trait_atlas = atlas.convert("RGBA")
        tile = self.trait_atlas.crop((column * 72, row * 46, (column + 1) * 72, (row + 1) * 46))
        hue_band, saturation, light = tile.convert("RGB").convert("HSV").split()
        # Preserve the gold iris, highlights and dark pupil in the cyan master artwork.
        shift = hue - round(.53 * 255)
        hue_band = hue_band.point([(i + shift) % 256 if i < 16 or i > 65 else i for i in range(256)])
        colored = Image.merge("HSV", (hue_band, saturation, light)).convert("RGB")
        colored.putalpha(tile.getchannel("A"))
        return colored

    def _draw_trait_fish(self, frame, fish, stroke, bank, growth, x, y):
        identifier, _, _, _, heading, _, traits = fish
        depth, fin, tail, pattern = (traits[key] for key in ("body_depth", "fin_span", "tail", "pattern"))
        row = (int(depth > .36) + int(depth > .685)) * 16 + int(fin > .54) * 8 + int(tail > .545) * 4
        row += int(pattern >= .28) + int(pattern >= .54) + int(pattern >= .77)
        _, burst, elapsed, _ = self.detail_motion[identifier]
        column = int(stroke * 1.5) % 6 + (6 if burst > .35 or abs(bank) > .62 else 0)
        if .025 < elapsed < .48:
            column = 14 if elapsed < .26 else 15
        hue = round(traits["hue"] * 255)
        side = cos(heading)
        broad = abs(side)
        face = max(0.0, min(1.0, (.48 - broad) / .40))
        tile = self.trait_tile(row, column, hue)
        scale = .8 * growth
        proportions = (.82 + .44 * traits["length"]) / 1.04
        size = (max(1, round(72 * scale * proportions * (.38 + .62 * broad))), max(1, round(46 * scale)))
        sprite = tile.resize(size, Image.Resampling.BILINEAR)
        if side < 0:
            sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pitch = (-1 if side >= 0 else 1) * (sin(heading) * 29 - bank * 6)
        sprite = sprite.rotate(pitch, Image.Resampling.BILINEAR, expand=True)
        if face:
            head = self.trait_tile(row, 12 if sin(heading) >= 0 else 13, hue)
            head = head.resize((round(72 * scale), round(46 * scale)), Image.Resampling.BILINEAR)
            side_view = Image.new("RGBA", head.size)
            side_view.paste(sprite, ((head.width - sprite.width) // 2, (head.height - sprite.height) // 2))
            sprite = Image.blend(side_view, head, face)
        top = y - sprite.height // 2
        bounds = sprite.getbbox()
        if self.light and bounds:
            top = max(top, self.light.fish_top - bounds[1])
        frame.paste(sprite, (x - sprite.width // 2, top), sprite)

    def _draw_ascii(self, frame, x, y, heading, growth, stroke, cadence):
        tile = self.ascii_sprite
        width, height = tile.size
        sprite = Image.new("RGBA", (width, height + 4))
        sprite.paste(tile.crop((0, 0, width - 5, height)), (0, 2))
        tail_y = 2 + round(1.7 * cadence * sin(stroke * pi / 2))
        sprite.paste(tile.crop((width - 5, 0, width, height)), (width - 5, tail_y))
        side = cos(heading)
        size = (max(12, round(width * growth * (.44 + .56 * abs(side)))), round(sprite.height * growth))
        sprite = sprite.resize(size, Image.Resampling.BILINEAR)
        if side > 0:
            sprite = sprite.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        pitch = (1 if side < 0 else -1) * 24 * sin(heading)
        sprite = sprite.rotate(pitch, Image.Resampling.BILINEAR, expand=True)
        top = y - sprite.height // 2
        if self.light:
            top = max(top, self.light.fish_top)
        frame.paste(sprite, (x - sprite.width // 2, top), sprite)

    def _draw_fish(self, frame, draw, fish, stroke, speed, bank, night, ascii_fish):
        identifier, name, x, y, heading, age, traits = fish
        right = cos(heading) >= 0
        growth = 0.54 + 0.46 * min(1.0, age / 32)
        x, y = world_x(x), world_y(y)
        if identifier == ascii_fish and self.ascii_sprite is not None:
            self._draw_ascii(frame, x, y, heading, growth, stroke, self.detail_motion[identifier][3])
            return
        if "body_depth" in traits:
            self._draw_trait_fish(frame, fish, stroke, bank, growth, x, y)
            return
        if name not in self.fish:
            if self.light:
                y = max(y, self.light.fish_top + 5)
            w = round(18 * growth)
            color = f"hsl({round(360 * traits['hue'])},64%,{24 if night else 64}%)"
            draw.ellipse((x - w, y - 5, x + w, y + 5), fill=color)
            tail = x - w if right else x + w
            tip = tail - 9 if right else tail + 9
            draw.polygon(((tail, y), (tip, y - 5), (tip, y + 5)), fill=color)
            return
        side = "prawo" if right else "lewo"
        frames = self.fish[name][side]
        index = int(stroke) % len(frames)
        surface = frames[index]
        default = self.baselines[name]
        foreshorten = .66 + .34 * abs(cos(heading))
        if name == "matuzale":
            foreshorten = .80 + .20 * abs(cos(heading))
        body_scale = growth * foreshorten * (1 + (traits["length"] - default[1]) * .68)
        beat = sin(stroke * pi / 2)
        tail_factor = 1 + (traits["tail"] - default[2]) * .77 + .12 * beat
        source_tail = max(1, round(surface.width * 0.29))
        tail = max(1, round(source_tail * body_scale * tail_factor))
        w = tail + max(1, round((surface.width - source_tail) * body_scale))
        h = max(1, round(surface.height * growth))
        shift = round((traits["hue"] - default[0]) * 256) % 256
        saturation = round(100 + (traits["pattern"] - default[3]) * 105)
        lean = -sin(heading) * (1 if right else -1)
        amplitude = 13 if name == "matuzale" else 21
        # Quantization retains crisp pixels and keeps the pose cache bounded.
        tilt = 4 * round((lean * amplitude + 8 * bank + 2 * beat) / 4)
        illumination = 0 if night else None
        if night and self.sign:
            dx = (x - self.sign.position[0] - 35) / 63
            dy = (y - self.sign.position[1] - 13) / 52
            illumination = max(0, round(4 * (1 - dx * dx - dy * dy)))
        sprite = self._posed_sprite(name, side, index, w, h, tail, shift, saturation, tilt, illumination)
        y += round((.75 + min(speed, 65) * .014) * beat)
        top = y - sprite.height // 2
        if self.light:
            top = max(top, self.light.fish_top)
        frame.paste(sprite, (x - sprite.width // 2, top), sprite)

    def render(self, state):
        counts = state.get("billboard", {})
        board_night = counts.get("night", state["hour"] >= 22 or state["hour"] < 7)
        night = board_night and self.light is None
        frame = (self.night_background if night else self.background).copy()
        draw = ImageDraw.Draw(frame)
        if self.sign and counts and (self.light is None or not board_night):
            face = self.sign.face(counts["population"], counts["generation"], night)
            frame.paste(face, self.sign.position, face)
        motion = state["motion"]
        hour = state.get("day_hour", state["hour"])
        weather = state.get("weather") or {}
        if self.light:
            self.light.plankton(ImageDraw.Draw(frame, "RGBA"), hour, motion, weather.get("surface", 0))
        delta = 0 if self.last_motion is None else max(0.0, motion - self.last_motion)
        self.last_motion = motion
        gait = state.get("gait", {})
        locomotion = state.get("locomotion", {})
        hidden, visible = [], []
        next_strokes = {}
        next_headings = {}
        details = {}
        for fish in state["fish"]:
            identifier = fish[0]
            speed, hiding = gait.get(identifier, (38.0, False))
            style = locomotion.get(identifier)
            cadence = {"perched": .30, "settling": .60, "drift": .50, "watch": .61}.get(style, 1)
            previous, old_bank = self.headings.get(identifier, (fish[4], 0))
            turn = atan2(sin(fish[4] - previous), cos(fish[4] - previous))
            if delta:
                target_bank = max(-1, min(1, turn / (delta * 3)))
                bank = old_bank + min(1, delta * 6) * (target_bank - old_bank)
            else:
                bank = old_bank
            stroke = (self.strokes.get(identifier, identifier * 1.61)
                      + delta * cadence * (1.55 + min(speed, 110) * .078 + abs(bank) * 1.9)) % 4
            next_strokes[identifier] = stroke
            next_headings[identifier] = (fish[4], bank)
            if "body_depth" in fish[-1]:
                old_speed, old_burst, _, _ = self.detail_motion.get(identifier, (speed, 0, 0, 1))
                kick = max(0, speed - old_speed) / max(1, delta * 95)
                burst = min(1, max(kick, .72 if style == "dart" else 0, old_burst * max(0, 1 - delta / .3)))
                details[identifier] = (speed, burst * cadence, motion - state.get("bites", {}).get(identifier, -1e9),
                                       cadence)
            (hidden if hiding else visible).append((fish, stroke, speed, bank))
        self.strokes = next_strokes
        self.headings = next_headings
        self.detail_motion = details
        ascii_fish = state.get("ascii_fish")
        for pose in hidden:
            self._draw_fish(frame, draw, *pose, night, ascii_fish)
        if hidden and self.castle_front is not None:
            walls = self.castle_front[night]
            frame.paste(walls, (174, 207), walls)
            if any(175 < world_x(fish[2]) < 329 for fish, *_ in hidden):
                for x in (187, 313):
                    draw.line((x, 240, x, 247), fill=(88, 76, 48) if night else (197, 146, 80), width=2)
        for position, period, phase, strips in self.patches:
            strip = strips[night]
            detail = strip[int(((motion / period + phase) % 1) * len(strip))]
            frame.paste(detail, position, detail)
        crawl = motion / 88.5 % 2
        turn = "prawo" if crawl < 1 else "lewo"
        snail = (self.night_snail if night else self.snail)[turn][int(motion / 0.35) % 2]
        frame.paste(snail, (18 + round(sin(crawl * pi / 2) * 55), 303 - snail.height), snail)
        for i in range(5):
            rise = (motion * (15 + i % 3) + i * 47) % 235
            y = round(247 - rise)
            x = round(457 - .030 * rise + sin(i + rise / 14) * (1.4 + rise / 100))
            r = 1 + int(rise > 68) + int(i % 3 == 0 and rise > 164)
            draw.ellipse((x - r, y - r, x + r, y + r), outline=(22, 51, 62) if night else (65, 137, 139))
            draw.point((x - 1, y - r), fill=(48, 75, 82) if night else (146, 200, 185))
        for source, x, y, stock in (state.get("habitat") or {}).get("patches", ()):
            px, py = world_x(x), world_y(y)
            if source == "plants":
                for i in range(-2, 3):
                    dx = i * 6 + round(2 * sin(motion * .75 + i + px))
                    draw.polygon([(px, 304), (px + dx - 3, 286), (px + dx, py + abs(i) * 4),
                                  (px + dx + 2, 292)], fill="#288467" if stock else "#235547")
            for i in range(stock):
                angle = i * 2.4 + motion * .34
                u, v = px + round(cos(angle) * i * 2), py + round(sin(angle) * i * 1.7)
                draw.ellipse((u-1, v-1, u+1, v+1), fill="#b3ea78" if source == "plants" else "#79f3d9")
        for x, y in state["food"]:
            x, y = world_x(x), world_y(y)
            draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=(64, 59, 44) if night else (208, 159, 98))
            draw.line((x - 1, y - 1, x, y - 1), fill=(81, 83, 71) if night else (249, 219, 158))
        for pose in visible:
            self._draw_fish(frame, draw, *pose, night, ascii_fish)
        if self.light:
            frame = self.light.paint(frame, hour, motion, weather)
            if state.get("gulls"):
                draw_gulls(frame, state["gulls"], LCD_WIDTH / WIDTH)
            if self.sign and counts and board_night:
                face = self.sign.face(counts["population"], counts["generation"], True)
                frame.paste(face, self.sign.position, face)
        return frame


def rgb565(image):
    channels = np.asarray(image).astype(np.uint16)
    colors = ((channels[:, :, 0] & 0xF8) << 8) | ((channels[:, :, 1] & 0xFC) << 3) | (channels[:, :, 2] >> 3)
    return colors.astype(">u2", copy=False)


def wire_bytes(boxes):
    return sum(2 * (right - left) * (bottom - top) + WINDOW_BYTES for left, top, right, bottom in boxes)


def dirty_boxes(previous, current, tile=DEFAULT_TILE):
    if previous is None:
        return [FULL]
    width, height = tile
    changed = previous != current
    grid = changed.reshape(LCD_HEIGHT // height, height, LCD_WIDTH // width, width).any(axis=(1, 3))
    active, finished = {}, []
    for y, row in enumerate(grid):
        indices = np.flatnonzero(row).tolist()
        runs = []
        for x in indices:
            if runs and runs[-1][1] == x:
                runs[-1] = runs[-1][0], x + 1
            else:
                runs.append((x, x + 1))
        current_row = {}
        for start, end in runs:
            old = active.pop((start, end), None)
            top = y * height if old is None else old[1]
            current_row[(start, end)] = (start * width, top, end * width, (y + 1) * height)
        finished.extend(active.values())
        active = current_row
    finished.extend(active.values())
    # Clip each tile run to its exact ink bounds. Thin sprites and glints often cover
    # only a few rows of a tile, and SPI transfer dominates the frame budget.
    mask = Image.fromarray(changed.view(np.uint8))
    clipped = []
    for region in finished:
        left, top = region[:2]
        x0, y0, x1, y1 = mask.crop(region).getbbox()
        clipped.append((left + x0, top + y0, left + x1, top + y1))
    return [FULL] if wire_bytes(clipped) >= wire_bytes([FULL]) else sorted(clipped, key=lambda box: (box[1], box[0]))


class Shield:
    def __init__(self, bus, select, dc, reset, light):
        self.bus, self.select, self.dc, self.reset, self.light = bus, select, dc, reset, light

    @contextmanager
    def selected(self):
        self.select.off()
        try:
            yield
        finally:
            self.select.on()

    def command(self, code, *parameters):
        self.dc.off()
        self.bus.writebytes2(bytes((0, code)))
        if parameters:
            self.dc.on()
            self.bus.writebytes2(pack(">" + "H" * len(parameters), *parameters))

    def initialize(self, rotate):
        self.light.off()
        sleep(0.005)
        self.reset.off()
        sleep(0.020)
        self.reset.on()
        sleep(0.150)
        with self.selected():
            for code, *parameters in INIT:
                self.command(code, *parameters)
            self.command(0x36, 0xA8 if rotate else 0x68)
            self.command(0x11)
        sleep(0.150)
        with self.selected():
            self.command(0x29)
        sleep(0.020)

    def rectangle(self, bounds, pixels):
        left, top, right, bottom = bounds
        with self.selected():
            self.command(0x2A, left >> 8, left & 255, (right - 1) >> 8, (right - 1) & 255)
            self.command(0x2B, top >> 8, top & 255, (bottom - 1) >> 8, (bottom - 1) & 255)
            self.command(0x2C)
            self.dc.on()
            self.bus.writebytes2(pixels[top:bottom, left:right].tobytes())


@contextmanager
def hardware(speed):
    try:
        from gpiozero import OutputDevice
        from spidev import SpiDev
    except ImportError as error:
        raise OSError("Tryb TFT wymaga pakietów python3-gpiozero i python3-spidev.") from error
    with ExitStack() as cleanup:
        spi = SpiDev()
        cleanup.callback(spi.close)
        try:
            spi.open(0, 0)
            spi.no_cs = True
            spi.mode = 0
            spi.bits_per_word = 8
            spi.max_speed_hz = speed
            select = cleanup.enter_context(OutputDevice(5, initial_value=True))
            dc = cleanup.enter_context(OutputDevice(25))
            reset = cleanup.enter_context(OutputDevice(27, initial_value=True))
            light = cleanup.enter_context(OutputDevice(18, initial_value=False))
        except Exception as error:
            raise OSError("Nie udało się otworzyć SPI0 lub GPIO ekranu Waveshare: " + str(error)) from error
        yield Shield(spi, select, dc, reset, light)


def refresh_frame(shield, scene, state, previous):
    pixels = rgb565(scene.render(state))
    for region in dirty_boxes(previous, pixels):
        shield.rectangle(region, pixels)
    return pixels


class DisplayLoop:
    def __init__(self, shield, state_reader, fps, on_error):
        self.shield, self.reader, self.fps, self.on_error = shield, state_reader, fps, on_error
        self.stop = Event()
        self.thread = Thread(target=self._loop, name="waveshare-tft", daemon=True)

    def _loop(self):
        try:
            scene = Scene()
            previous = None
            while not self.stop.is_set():
                started = monotonic()
                state = self.reader()
                first_frame = previous is None
                previous = refresh_frame(self.shield, scene, state, previous)
                if first_frame:
                    self.shield.light.on()
                self.stop.wait(max(0.0, 1 / self.fps - (monotonic() - started)))
        except Exception as error:
            self.on_error(error)

    def close(self):
        self.stop.set()
        self.thread.join()
        self.shield.light.off()
