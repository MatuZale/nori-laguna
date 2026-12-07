"""A small, shared-palette day cycle for Nori's pixel-art scene."""

from functools import lru_cache
from math import ceil, cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw


SKY_STEPS_PER_HOUR = 2
BEAM_WIDTH, BEAM_HEIGHT = 256, 232
STARS = ((19, 7), (54, 17), (87, 5), (121, 21), (158, 10), (203, 5),
         (227, 16), (258, 8), (295, 17), (330, 7), (362, 14), (390, 4), (445, 13), (465, 6))


def mix(first, second, amount):
    return tuple(round(a + (b - a) * amount) for a, b in zip(first, second))


def smooth(value):
    value = min(1.0, max(0.0, value))
    return value * value * (3 - 2 * value)


def moon_sprite():
    sprite = Image.new("RGBA", (18, 18))
    draw = ImageDraw.Draw(sprite)
    draw.ellipse((1, 1, 16, 16), fill=(177, 209, 250))
    draw.ellipse((2, 1, 15, 14), fill=(215, 234, 252))
    draw.rectangle((4, 7, 5, 8), fill=(167, 193, 224))
    draw.ellipse((7, -1, 20, 13), fill=(0, 0, 0, 0))
    return sprite


MOON = moon_sprite()


def draw_gulls(frame, birds, scale):
    draw = ImageDraw.Draw(frame, "RGBA")
    for x, y, phase, direction in birds:
        x, y = round(x * scale), round(y)
        stroke = round(3 * sin(phase))
        draw.line(((x-8, y+stroke+1), (x-4, y-2+stroke), (x, y), (x+4, y-3+stroke), (x+8, y+stroke)),
                  fill=(36, 57, 72), width=2)
        draw.line(((x-6, y+stroke), (x-4, y-2+stroke), (x, y), (x+4, y-3+stroke), (x+6, y+stroke-1)),
                  fill=(218, 234, 239))
        draw.line((x-2*direction, y+1, x+3*direction, y), fill=(244, 241, 220))
        draw.point((x+4*direction, y), fill=(248, 177, 108))


def make_beams(path):
    import numpy as np

    y, x = np.mgrid[:BEAM_HEIGHT, :BEAM_WIDTH].astype(float)
    depth = y / (BEAM_HEIGHT - 1)
    entry = np.clip(y / 8, 0, 1)
    reach = np.clip(1 - depth, 0, 1) ** 1.65 * (entry ** 2 * (3 - 2 * entry))
    x -= BEAM_WIDTH / 2
    haze = np.exp(-.5 * (x / (18 + depth * 42)) ** 2) * reach
    shaft = np.zeros_like(haze)
    warm_fringe, cool_fringe = np.zeros_like(haze), np.zeros_like(haze)
    for offset, strength in ((-31, .48), (-19, .62), (-8, 1), (6, .86), (18, .64), (28, .40)):
        center = offset * (1 + depth * 1.58) + 1.6 * np.sin(y / 26 + offset)
        width = 2.2 + depth * (8 + abs(offset) * .12)
        shaft += strength * np.exp(-.5 * ((x - center) / width) ** 2) * reach
        edge = width * 1.48 + depth * 2.8
        spread = .66 + depth * 2.2
        warm_fringe += strength * np.exp(-.5 * ((x - center + edge) / spread) ** 2) * reach
        cool_fringe += strength * np.exp(-.5 * ((x - center - edge) / spread) ** 2) * reach
    atlas = Image.new("RGBA", (BEAM_WIDTH * 2, BEAM_HEIGHT))
    for i, (color, fog, strength) in enumerate((((252, 216, 145), (150, 218, 202), 1.0),
                                               ((152, 206, 252), (92, 161, 231), .56))):
        core = shaft * 44
        mist = haze * 23
        red = warm_fringe * (28 if i == 0 else 0)
        blue = cool_fringe * (32 if i == 0 else 0)
        total = core + mist + red + blue
        premultiplied = (core[:, :, None] * color + mist[:, :, None] * fog
                         + red[:, :, None] * (255, 112, 82) + blue[:, :, None] * (79, 181, 255))
        rgba = np.empty((*haze.shape, 4), dtype=np.uint8)
        rgba[:, :, :3] = premultiplied / np.maximum(total[:, :, None], 1e-8)
        rgba[:, :, 3] = np.clip(total * strength, 0, 116)
        atlas.paste(Image.fromarray(rgba), (i * BEAM_WIDTH, 0))
    atlas.save(path)


class LagoonLight:
    def __init__(self, settings, width, atlas):
        self.width = width
        self.waterline = settings["waterline"]
        self.phases = settings["phases"]
        self.waves = settings["waves"]
        self.fish_top = self.waterline + ceil(sum(abs(height) for height, _, _ in self.waves)) + 3
        self.sun_hours = settings["sun"]
        self.moon_hours = settings["moon"]
        with Image.open(atlas) as image:
            self.beams = tuple(image.crop((i * BEAM_WIDTH, 0, (i + 1) * BEAM_WIDTH, BEAM_HEIGHT))
                               for i in range(2))

    def background(self, original):
        import numpy as np

        # Fade the static highlights baked into the upper water. The moving beams relight this area.
        water = np.asarray(original).copy()
        rows = water[self.waterline:202].astype(float)
        start, stop = round(self.width * .86), round(self.width * .97)
        ambient = rows[:, start:stop].mean(axis=1, keepdims=True)
        fade = np.clip((202 - np.arange(self.waterline, 202)) / 65, 0, 1)[:, None, None] * .76
        water[self.waterline:202] = np.rint(rows - np.maximum(0, rows - ambient) * fade)
        return Image.fromarray(water)

    @lru_cache(maxsize=12)
    def plate(self, slot):
        hour = slot / SKY_STEPS_PER_HOUR
        for first, last in zip(self.phases, self.phases[1:]):
            if hour <= last[0]:
                fraction = smooth((hour - first[0]) / (last[0] - first[0]))
                gain, lift, top, horizon = (mix(a, b, fraction) for a, b in zip(first[1:], last[1:]))
                break
        lut = [round(base * scale * (255 - floor) / 65025 + floor)
               for scale, floor in zip(gain, lift) for base in range(256)]
        band = Image.new("RGB", (1, self.waterline - 3))
        band.putdata([mix(top, horizon, smooth(y / self.waterline))
                      for y in range(band.height)])
        return lut, band.resize((self.width, band.height), Image.Resampling.NEAREST), horizon

    def orbital(self, hour, hours):
        rising, setting = hours
        elapsed = (hour - rising) % 24
        duration = setting - rising
        if elapsed >= duration:
            return 0, 0, 0
        phase = elapsed / duration
        height = sin(pi * phase)
        strength = smooth(min(elapsed, duration - elapsed) / .8)
        return 20 + (self.width - 40) * phase, self.waterline - 7 - 11 * height, strength

    def wave(self, x, seconds, surface=0):
        crest, slope = self.waterline, 0.0
        for height, frequency, speed in self.waves:
            phase = x * frequency - seconds * speed
            height *= 1 + 1.65 * surface
            crest += height * sin(phase)
            slope += height * frequency * cos(phase)
        return crest, slope

    def water_edge(self, frame, sky, seconds, source, lunar, surface=0):
        mask = Image.new("L", sky.size)
        edge = ImageDraw.Draw(mask)
        draw = ImageDraw.Draw(frame, "RGBA")
        source_x, _, strength = source
        color = (155, 214, 249) if lunar else (255, 237, 177)
        for x in range(0, self.width, 3):
            height, slope = self.wave(x + 1, seconds, surface)
            y = round(height)
            edge.rectangle((x, 0, x + 2, y - 1), fill=255)
            alignment = max(0, 1 - abs(slope - .035) * 8)
            local = max(0, 1 - abs(x - source_x) / 84) ** 2
            sparkle = round(strength * alignment ** 3 * local * (96 if lunar else 179))
            draw.line((x, y, x + 2, y), fill=(*color, 17 + sparkle))
            if not lunar and sparkle > 34:
                draw.point((x, y + 1), fill=(255, 119, 90, sparkle // 2))
                draw.point((x + 2, y + 1), fill=(115, 216, 255, sparkle // 2))
        frame.paste(sky, (0, 0), mask)

    @lru_cache(maxsize=24)
    def shaft(self, slot, lunar):
        x, _, strength = self.orbital(slot / SKY_STEPS_PER_HOUR, self.moon_hours if lunar else self.sun_hours)
        if not strength:
            return None
        lean = (self.width / 2 - x) / self.width * .74
        shift = abs(lean) * BEAM_HEIGHT
        offset = round(shift) if lean < 0 else 0
        beam = self.beams[lunar].transform((BEAM_WIDTH + round(shift) + 1, BEAM_HEIGHT),
                                          Image.Transform.AFFINE, (1, -lean, -offset, 0, 1, 0),
                                          Image.Resampling.BILINEAR)
        mask = beam.getchannel("A")
        strength *= 1.55 if lunar else 1.0
        if strength != 1:
            mask = mask.point([min(255, round(i * strength)) for i in range(256)])
        return beam, (round(x) - BEAM_WIDTH // 2 - offset, self.waterline + 1), mask

    @lru_cache(maxsize=12)
    def moon_glow(self, slot, cloud_band):
        import numpy as np

        x, _, strength = self.orbital(slot / SKY_STEPS_PER_HOUR, self.moon_hours)
        if not strength:
            return None
        top = self.fish_top
        y, columns = np.mgrid[top:320, :self.width]
        depth = (y - top) / (320 - top)
        center = x + (self.width / 2 - x) * .54 * depth
        across = np.exp(-.5 * ((columns - center) / (43 + 54 * depth)) ** 2)
        fade = (1 - depth) ** 1.15 * np.clip((y - top) / 17, 0, 1)
        opacity = np.rint(102 * strength * (1 - .6 * cloud_band / 10) * fade * across).astype(np.uint8)
        glow = Image.new("RGB", (self.width, 320 - top), (82, 153, 215))
        return glow, (0, top), Image.fromarray(opacity)

    def plankton(self, draw, hour, seconds, surface):
        night = smooth((self.orbital(hour, self.moon_hours)[2] - self.orbital(hour, self.sun_hours)[2]) * 1.4)
        age = (seconds + 6) % 38
        glow = night * smooth(age / 3.2) * smooth((13 - age) / 4.0)
        if not glow:
            return
        for i in range(84):
            phase = seconds * (.47 + .06 * (i % 5)) + i * 2.4
            drift = seconds * (1.3 + .24 * (i % 4) + 1.1 * surface)
            x = round((37 + i * 83 + i * i * 23 + drift + sin(phase * .49) * 5) % self.width)
            y = round(43 + (i * 43 + i * i * 13) % 154 + sin(phase * .67) * 3)
            brightness = glow * (.30 + .70 * (.5 + .5 * sin(phase)) ** 2)
            if brightness > .44:
                draw.point([(x - 1, y), (x + 1, y), (x, y + 1)], fill=(12, 118, 251, round(88 * brightness)))
            draw.point((x, y), fill=(70, 196, 255, round(247 * brightness)))

    def sand_caustics(self, draw, x, seconds, strength):
        for i in range(8):
            phase = seconds * (1.2 + .09 * i) + i * 1.72
            center = x + (self.width / 2 - x) * .36 + (i - 3.5) * 16 + 12 * sin(phase)
            y = 304 + i % 4 * 3 + round(2 * sin(phase * .86))
            left, alpha = round(center), round(strength * (8 + 34 * (.5 + .5 * sin(phase)) ** 2))
            draw.line((left, y, left + 6 + i % 4, y), fill=(238, 211, 146, alpha))
            draw.line((left + 6 + i % 4, y, left + 12 + i % 4, y + 1), fill=(148, 226, 218, alpha // 2))

    def precipitation(self, draw, seconds, weather):
        rain = weather["rain"]
        solids = max(weather.get("snow", 0), weather.get("ice", 0))
        if rain:
            for i in range(8 + round(29 * rain)):
                cycle = seconds * (1.2 + i % 4 * .14) + i * .61803
                phase = cycle % 1
                x = (73 * i + 31 * int(cycle)) % self.width
                y = self.wave(x, seconds, weather["surface"])[0]
                if phase < .56:
                    drop = round(-4 + (y + 4) * phase / .56)
                    draw.line((x - 1, drop - 4, x, drop), fill=(200, 229, 244, round(165 * rain)))
                else:
                    ripple = (phase - .56) / .44
                    radius = 1 + round(ripple * 9)
                    draw.ellipse((x - radius, y, x + radius, y + 1 + ripple * 2),
                                 outline=(203, 236, 241, round(180 * rain * (1 - ripple))))
        if solids:
            for i in range(10 + round(30 * solids)):
                x = (i * 73 + seconds * 2 + 3 * sin(seconds + i)) % self.width
                y = (i * 13 + seconds * (48 if weather.get("ice") else 9 + i % 4)) % self.waterline
                draw.ellipse((x, y, x + 1, y + 1), fill=(224, 237, 244, 205))

    def paint(self, frame, hour, seconds, weather=None):
        slot = int((hour % 24) * SKY_STEPS_PER_HOUR)
        lut, sky_band, horizon = self.plate(slot)
        frame = frame.point(lut)
        cloud = weather["cloud"] if weather else 0
        glow = self.moon_glow(slot, round(10 * cloud))
        if glow:
            frame.paste(*glow)
        for is_moon in (True, False):
            shaft = self.shaft(slot, is_moon)
            if shaft:
                frame.paste(*shaft)
        sky = Image.new("RGB", (self.width, self.fish_top), horizon)
        sky.paste(sky_band, (0, 0))
        draw = ImageDraw.Draw(sky, "RGBA")
        if cloud:
            ImageDraw.Draw(frame, "RGBA").rectangle((0, 0, *frame.size), fill=(19, 38, 57, round(65 * cloud)))
            draw.rectangle((0, 0, *sky.size), fill=(74, 91, 109, round(201 * cloud)))
            for i in range(7):
                left = (i * 87 + seconds * (1 + i % 3 * .3)) % (self.width + 90) - 70
                top = 2 + i % 3 * 3
                draw.ellipse((left, top, left + 48 + i * 4, top + 6), fill=(153, 165, 176, round(82 * cloud)))
        if weather and weather["phase"] in ("fog", "mist"):
            density = 185 if weather["phase"] == "fog" else 95
            for row in range(self.waterline):
                draw.line((0, row, self.width, row), fill=(202, 212, 214, round(density * row / self.waterline)))
        if weather and weather["thunder"]:
            flash = smooth(1 - abs(seconds % 12.7 - 7.1) / .32)
            if flash:
                draw.rectangle((0, 0, *sky.size), fill=(219, 232, 250, round(33 * flash)))
        x, y, sunlight = self.orbital(hour, self.sun_hours)
        mx, my, moonlight = self.orbital(hour, self.moon_hours)
        sunlight *= 1 - cloud * .78
        moonlight *= 1 - cloud * .78
        if moonlight:
            alpha = round(138 * moonlight * (1 - sunlight))
            for i, (sx, sy) in enumerate(STARS):
                draw.point((sx, sy), fill=(211, 228, 249, alpha * (2 + i % 3) // 4))
        for (cx, cy, amount), lunar in (((mx, my, moonlight), True), ((x, y, sunlight), False)):
            if not amount:
                continue
            color = (144, 187, 255) if lunar else (255, 199, 98)
            for radius, alpha in ((20, 10), (14, 19), (10, 28)):
                bounds = tuple(round(v) for v in (cx-radius, cy-radius, cx+radius, cy+radius))
                draw.ellipse(bounds, fill=(*color, round(alpha * amount)))
            if lunar:
                mask = MOON.getchannel("A")
                if amount < 1:
                    mask = mask.point([round(i * amount) for i in range(256)])
                sky.paste(MOON, (round(cx) - 9, round(cy) - 9), mask)
            else:
                glow = .5 + .5 * sin(seconds * 2.6)
                radius = 7
                draw.ellipse((round(cx)-radius, round(cy)-radius, round(cx)+radius, round(cy)+radius),
                             fill=(255, 198, 104, round(246 * amount)))
                draw.ellipse((round(cx)-5, round(cy)-6, round(cx)+5, round(cy)+4),
                             fill=(255, 235 + round(14 * glow), 179, round(252 * amount)))
        brightest = (x, y, sunlight) if sunlight >= moonlight else (mx, my, moonlight)
        self.water_edge(frame, sky, seconds, brightest, sunlight < moonlight, weather["surface"] if weather else 0)
        if weather:
            self.precipitation(ImageDraw.Draw(frame, "RGBA"), seconds, weather)
        if sunlight:
            self.sand_caustics(ImageDraw.Draw(frame, "RGBA"), x, seconds, sunlight)
        return frame


if __name__ == "__main__":
    make_beams(Path(__file__).with_name("web") / "laguna-promienie.png")
