"use strict";

class LagoonLight {
  constructor(settings, width, beams) {
    this.settings = settings;
    this.width = width;
    this.beams = beams;
    this.fishTop = settings.waterline + Math.ceil(settings.waves.reduce((sum, [height]) => sum + Math.abs(height), 0)) + 3;
    this.stars = [[19, 7], [54, 17], [87, 5], [121, 21], [158, 10], [203, 5], [227, 16],
      [258, 8], [295, 17], [330, 7], [362, 14], [390, 4], [445, 13], [465, 6]];
    this.moon = document.createElement("canvas");
    this.moon.width = this.moon.height = 18;
    const glyph = this.moon.getContext("2d");
    LagoonLight.disk(glyph, 9, 9, 8, "#b1d1fa");
    LagoonLight.disk(glyph, 8, 8, 7, "#d7eafc");
    glyph.fillStyle = "#a7c1e0";
    glyph.fillRect(4, 7, 2, 2);
    glyph.globalCompositeOperation = "destination-out";
    LagoonLight.disk(glyph, 14, 6, 7, "#000");
    glyph.globalCompositeOperation = "source-over";
  }

  static smooth(value) {
    const t = Math.max(0, Math.min(1, value));
    return t * t * (3 - 2 * t);
  }

  background(original) {
    const canvas = document.createElement("canvas");
    canvas.width = original.width;
    canvas.height = original.height;
    const paint = canvas.getContext("2d");
    paint.drawImage(original, 0, 0);
    const { waterline } = this.settings;
    const rows = paint.getImageData(0, waterline, this.width, 202 - waterline);
    const start = Math.round(this.width * .86);
    const stop = Math.round(this.width * .97);
    for (let y = 0; y < rows.height; y++) {
      const offset = y * this.width * 4;
      const fade = Math.min(1, (rows.height - y) / 65) * .76;
      for (let channel = 0; channel < 3; channel++) {
        let total = 0;
        for (let x = start; x < stop; x++) total += rows.data[offset + x * 4 + channel];
        const ambient = total / (stop - start);
        for (let x = 0; x < this.width; x++) {
          const index = offset + x * 4 + channel;
          rows.data[index] -= Math.max(0, rows.data[index] - ambient) * fade;
        }
      }
    }
    paint.putImageData(rows, 0, waterline);
    return canvas;
  }

  static rgba(rgb, alpha = 1) {
    return "rgba(" + rgb.join(",") + "," + alpha + ")";
  }

  static disk(context, x, y, radius, color) {
    context.fillStyle = color;
    context.beginPath();
    context.arc(x, y, radius, 0, Math.PI * 2);
    context.fill();
  }

  palette(hour) {
    const frames = this.settings.phases;
    const i = frames.findIndex(frame => frame[0] > hour);
    const previous = frames[i - 1];
    const next = frames[i];
    const amount = LagoonLight.smooth((hour - previous[0]) / (next[0] - previous[0]));
    return previous.slice(1).map((tone, index) =>
      tone.map((value, channel) => Math.round(value + (next[index + 1][channel] - value) * amount)));
  }

  orbital(hour, [rise, set]) {
    const elapsed = (hour - rise + 24) % 24;
    const duration = set - rise;
    if (elapsed >= duration) return null;
    const phase = elapsed / duration;
    return {
      x: 20 + (this.width - 40) * phase,
      y: this.settings.waterline - 7 - 11 * Math.sin(Math.PI * phase),
      strength: LagoonLight.smooth(Math.min(elapsed, duration - elapsed) / .8),
    };
  }

  wave(x, seconds, rain = 0) {
    let crest = this.settings.waterline;
    let slope = 0;
    for (const [height, frequency, speed] of this.settings.waves) {
      const phase = x * frequency - seconds * speed;
      const amplitude = height * (1 + 1.65 * rain);
      crest += amplitude * Math.sin(phase);
      slope += amplitude * frequency * Math.cos(phase);
    }
    return [crest, slope];
  }

  waterEdge(context, crests, body, lunar) {
    const color = lunar ? [155, 214, 249] : [255, 237, 177];
    for (const [x, height, slope] of crests) {
      const y = Math.round(height);
      const alignment = Math.max(0, 1 - Math.abs(slope - .035) * 8);
      const local = Math.max(0, 1 - Math.abs(x - body.x) / 84) ** 2;
      const sparkle = body.strength * alignment ** 3 * local * (lunar ? .38 : .70);
      context.fillStyle = LagoonLight.rgba(color, .067 + sparkle);
      context.fillRect(x, y, 3, 1);
      if (!lunar && sparkle > .13) {
        context.fillStyle = LagoonLight.rgba([255, 119, 90], sparkle / 2);
        context.fillRect(x, y + 1, 1, 1);
        context.fillStyle = LagoonLight.rgba([115, 216, 255], sparkle / 2);
        context.fillRect(x + 2, y + 1, 1, 1);
      }
    }
  }

  shafts(context, body, lunar) {
    const width = this.beams.width / 2;
    const height = this.beams.height;
    const lean = (this.width / 2 - body.x) / this.width * .74;
    context.save();
    context.transform(1, 0, lean, 1, body.x - width / 2, this.settings.waterline + 1);
    context.globalAlpha = body.strength;
    context.imageSmoothingEnabled = true;
    context.drawImage(this.beams, lunar ? width : 0, 0, width, height, 0, 0, width, height);
    context.restore();
  }

  moonGlow(context, lunar) {
    const top = this.fishTop;
    const lean = (this.width / 2 - lunar.x) * .54 / (320 - top);
    context.save();
    context.transform(1, 0, lean, 1, lunar.x, top);
    context.scale(122, 245);
    const light = context.createRadialGradient(0, .24, 0, 0, .24, 1);
    light.addColorStop(0, LagoonLight.rgba([82, 153, 215], .43 * lunar.strength));
    light.addColorStop(.52, LagoonLight.rgba([82, 153, 215], .20 * lunar.strength));
    light.addColorStop(1, LagoonLight.rgba([82, 153, 215], 0));
    context.fillStyle = light;
    context.fillRect(-1, 0, 2, 1.24);
    context.restore();
  }

  plankton(context, hour, seconds, surface) {
    const moon = this.orbital(hour, this.settings.moon)?.strength ?? 0;
    const sun = this.orbital(hour, this.settings.sun)?.strength ?? 0;
    const night = LagoonLight.smooth((moon - sun) * 1.4);
    const age = (seconds + 6) % 38;
    const glow = night * LagoonLight.smooth(age / 3.2) * LagoonLight.smooth((13 - age) / 4);
    if (!glow) return;
    for (let i = 0; i < 84; i++) {
      const phase = seconds * (.47 + .06 * (i % 5)) + i * 2.4;
      const drift = seconds * (1.3 + .24 * (i % 4) + 1.1 * surface);
      const x = Math.round((37 + i * 83 + i * i * 23 + drift + Math.sin(phase * .49) * 5) % this.width);
      const y = Math.round(43 + (i * 43 + i * i * 13) % 154 + Math.sin(phase * .67) * 3);
      const brightness = glow * (.30 + .70 * (.5 + .5 * Math.sin(phase)) ** 2);
      if (brightness > .44) {
        context.fillStyle = LagoonLight.rgba([12, 118, 251], .345 * brightness);
        context.fillRect(x - 1, y, 3, 1);
        context.fillRect(x, y + 1, 1, 1);
      }
      context.fillStyle = LagoonLight.rgba([70, 196, 255], .97 * brightness);
      context.fillRect(x, y, 1, 1);
    }
  }

  sandCaustics(context, body, seconds) {
    const band = (x, y, length, color, strength) => {
      context.fillStyle = LagoonLight.rgba(color, strength);
      context.fillRect(Math.round(x), Math.round(y), length, 1);
    };
    for (let i = 0; i < 8; i++) {
      const phase = seconds * (1.2 + .09 * i) + i * 1.72;
      const x = body.x + (this.width / 2 - body.x) * .36 + (i - 3.5) * 16 + 12 * Math.sin(phase);
      const y = 304 + i % 4 * 3 + 2 * Math.sin(phase * .86);
      const alpha = body.strength * (.03 + .13 * (.5 + .5 * Math.sin(phase)) ** 2);
      band(x, y, 7 + i % 4, [238, 211, 146], alpha);
      band(x + 6 + i % 4, y + 1, 7, [148, 226, 218], alpha / 2);
    }
  }

  clouds(context, seconds, opacity) {
    context.fillStyle = LagoonLight.rgba([178, 191, 203], .43 * opacity);
    for (const [left, top, length, speed] of [[22, 7, 85, 1.2], [181, 3, 119, .55], [370, 9, 73, .9]]) {
      const x = Math.round((left + seconds * speed) % (this.width + 140)) - 40;
      context.fillRect(x, top + 5, length, 2);
      context.fillRect(x + 10, top + 3, length - 17, 2);
      context.fillRect(x + 26, top + 1, Math.round(length * .51), 2);
    }
  }

  rainOnWater(context, seconds, rain, surface) {
    context.save();
    context.lineWidth = 1.03;
    const count = 10 + Math.round(34 * rain);
    for (let i = 0; i < count; i++) {
      const phase = seconds * (1.13 + i % 4 * 0.16) + i * 0.61803;
      const cycle = Math.floor(phase);
      const fraction = phase - cycle;
      const x = ((i * 73 + cycle * 31 + 997 * count) % this.width + this.width) % this.width;
      const y = this.wave(x, seconds, surface)[0];
      if (fraction < .56) {
        const tail = Math.min(y - 2, fraction / .56 * (y + 8) - 8);
        context.strokeStyle = LagoonLight.rgba([205, 230, 239], rain * (.27 + i % 3 * .14));
        context.beginPath();
        context.moveTo(x + (tail - y) * .22 - 1.3, tail - 6);
        context.lineTo(x + (tail - y) * .22, tail);
        context.stroke();
      } else if (fraction >= .56) {
        const ripple = (fraction - .56) / .44;
        context.strokeStyle = LagoonLight.rgba([200, 237, 244], rain * (1 - ripple) * .76);
        context.beginPath();
        context.ellipse(x, y + ripple * 2.4, 1 + 11 * ripple, .48 + ripple * 2.1, 0, 0, Math.PI * 2);
        context.stroke();
      }
    }
    context.restore();
  }

  paint(context, hour, seconds, weather, still = false) {
    const [gain, lift, top, horizon] = this.palette(hour);
    const cloud = weather?.cloud ?? 0;
    const rain = weather?.rain ?? 0;
    const surface = weather?.surface ?? rain;
    const { waterline, moon, sun } = this.settings;
    const solar = this.orbital(hour, sun);
    const lunar = this.orbital(hour, moon);
    for (const body of [solar, lunar]) {
      if (body) body.strength *= 1 - cloud * .78;
    }
    context.save();
    context.globalCompositeOperation = "multiply";
    context.fillStyle = LagoonLight.rgba(gain.map((value, i) => value * (1 - cloud * [.27, .23, .15][i])));
    context.fillRect(0, 0, this.width, 320);
    context.globalCompositeOperation = "screen";
    context.fillStyle = LagoonLight.rgba(lift);
    context.fillRect(0, 0, this.width, 320);
    context.globalCompositeOperation = "source-over";
    if (lunar) {
      this.moonGlow(context, lunar);
      this.shafts(context, lunar, true);
    }
    if (solar) this.shafts(context, solar, false);
    const crests = [];
    context.save();
    context.beginPath();
    for (let x = 0; x < this.width; x += 3) {
      const [crest, slope] = this.wave(x + 1, seconds, surface);
      crests.push([x, crest, slope]);
      context.rect(x, 0, 3, Math.round(crest));
    }
    context.clip();
    const sky = context.createLinearGradient(0, 0, 0, waterline - 3);
    sky.addColorStop(0, LagoonLight.rgba(top));
    sky.addColorStop(1, LagoonLight.rgba(horizon));
    context.fillStyle = sky;
    context.fillRect(0, 0, this.width, this.fishTop);
    if (cloud > 0) {
      const veil = context.createLinearGradient(0, 0, 0, waterline);
      veil.addColorStop(0, LagoonLight.rgba([33, 54, 75], cloud * .87));
      veil.addColorStop(1, LagoonLight.rgba([128, 150, 166], cloud * .80));
      context.fillStyle = veil;
      context.fillRect(0, 0, this.width, waterline + 7);
      this.clouds(context, seconds, cloud * (1 - .25 * rain));
    }
    if (weather?.phase === "fog" || weather?.phase === "mist") {
      const mist = context.createLinearGradient(0, 0, 0, waterline);
      mist.addColorStop(0, "rgba(192,202,206,.08)");
      mist.addColorStop(1, LagoonLight.rgba([202, 212, 214], weather.phase === "fog" ? .75 : .38));
      context.fillStyle = mist;
      context.fillRect(0, 0, this.width, waterline + 5);
    }
    const flash = (weather?.thunder ?? (rain > .75)) && !still ? Math.max(0, 1 - Math.abs(seconds % 12.7 - 7.1) / .15) : 0;
    if (flash > 0) {
      context.fillStyle = LagoonLight.rgba([219, 232, 250], flash * .24);
      context.fillRect(0, 0, this.width, waterline + 7);
    }
    if (lunar) {
      this.stars.forEach(([x, y], i) => {
        context.fillStyle = LagoonLight.rgba([211, 228, 249],
          .54 * lunar.strength * (1 - (solar?.strength ?? 0)) * (2 + i % 3) / 4);
        context.fillRect(x, y, 1, 1);
      });
    }
    for (const [body, isMoon] of [[lunar, true], [solar, false]]) {
      if (!body) continue;
      const { x, y, strength } = body;
      const color = isMoon ? [144, 187, 255] : [255, 199, 98];
      for (const [radius, alpha] of [[20, .04], [14, .075], [10, .11]]) {
        LagoonLight.disk(context, x, y, radius, LagoonLight.rgba(color, alpha * strength));
      }
      if (isMoon) {
        context.globalAlpha = strength;
        context.drawImage(this.moon, Math.round(x) - 9, Math.round(y) - 9);
        context.globalAlpha = 1;
      } else {
        const glow = .5 + .5 * Math.sin(seconds * 2.6);
        LagoonLight.disk(context, x, y, 7, LagoonLight.rgba([255, 198, 104], .96 * strength));
        LagoonLight.disk(context, x, y - 1, 5,
          LagoonLight.rgba([255, 235 + Math.round(14 * glow), 179], .99 * strength));
      }
    }
    const solids = Math.max(weather?.snow ?? 0, weather?.ice ?? 0);
    if (solids > 0) {
      const icy = (weather.ice ?? 0) > 0;
      for (let i = 0; i < 10 + 32 * solids; i++) {
        const x = (73 * i + (icy ? 1 : 4) * Math.sin(seconds + i) + seconds * 2) % this.width;
        const y = (i * 13 + seconds * (icy ? 48 : 9 + i % 4)) % (waterline + 5);
        LagoonLight.disk(context, x, y, icy ? .85 : .65 + (i % 3) * .28, "rgba(224,237,244,.82)");
      }
    }
    context.restore();
    const moonIsBrighter = (lunar?.strength ?? 0) > (solar?.strength ?? 0);
    this.waterEdge(context, crests, (moonIsBrighter ? lunar : solar) ?? { x: 0, strength: 0 }, moonIsBrighter);
    if (rain > 0) this.rainOnWater(context, seconds, rain, surface);
    if (solar) this.sandCaustics(context, solar, seconds);
    context.restore();
  }

  gulls(context, birds, scale, drift, demo) {
    for (const [worldX, skyY, phase, direction] of birds) {
      const x = Math.round(worldX * scale + direction * drift * (this.width + 48 * scale) / (demo ? 5.2 : 7.4));
      const y = Math.round(skyY);
      const stroke = Math.round(3 * Math.sin(phase + 11 * drift));
      context.beginPath();
      context.moveTo(x - 8, y + stroke + 1);
      context.lineTo(x - 4, y - 2 + stroke);
      context.lineTo(x, y);
      context.lineTo(x + 4, y - 3 + stroke);
      context.lineTo(x + 8, y + stroke);
      context.lineWidth = 2;
      context.strokeStyle = "#243948";
      context.stroke();
      context.beginPath();
      context.moveTo(x - 6, y + stroke);
      context.lineTo(x - 4, y - 2 + stroke);
      context.lineTo(x, y);
      context.lineTo(x + 4, y - 3 + stroke);
      context.lineTo(x + 6, y + stroke - 1);
      context.lineWidth = 1;
      context.strokeStyle = "#daeaef";
      context.stroke();
      context.fillStyle = "#f4f1dc";
      context.fillRect(x - 2, y, 5, 1);
      context.fillStyle = "#f8b16c";
      context.fillRect(x + 4 * direction, y, 1, 1);
    }
  }
}
