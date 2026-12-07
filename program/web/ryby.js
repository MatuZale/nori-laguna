"use strict";

// Coordinates in the artwork run from the caudal peduncle on the left to the mouth on the right.
class LagoonFish {
  constructor(traits) {
    this.h = traits.hue * 360;
    this.height = 7.1 + 10.6 * traits.body_depth;
    this.stretch = .82 + .44 * traits.length;
    this.tail = traits.tail;
    this.sail = traits.fin_span;
    this.pattern = traits.pattern;
    this.tailLength = 10 + 13 * this.tail;
    this.frontWidth = 3.4 + this.height * .25;
    this.torso = this.paintBody();
    this.dorsal = this.paintDorsal();
    this.fluke = this.paintTail();
  }

  ink(shift, saturation, light, opacity = 1) {
    return "hsla(" + (this.h + shift) + "," + saturation + "%," + light + "%," + opacity + ")";
  }

  static plate(paint) {
    const canvas = document.createElement("canvas");
    canvas.width = 288;
    canvas.height = 224;
    const ctx = canvas.getContext("2d");
    ctx.setTransform(4, 0, 0, 4, 160, 112);
    ctx.lineJoin = ctx.lineCap = "round";
    paint(ctx);
    return canvas;
  }

  static layer(ctx, plate) {
    ctx.drawImage(plate, -40, -28, 72, 56);
  }

  outline(ctx) {
    const h = this.height;
    ctx.beginPath();
    ctx.moveTo(-20, -.13 * h);
    ctx.bezierCurveTo(-14, -.25 * h, -8, -.98 * h, 2, -h);
    ctx.bezierCurveTo(13, -1.08 * h, 17.8, -.44 * h, 22.2, -.22 * h);
    ctx.quadraticCurveTo(25, -.04 * h, 22.9, .12 * h);
    ctx.bezierCurveTo(16.5, .47 * h, 12, 1.01 * h, 2, .92 * h);
    ctx.bezierCurveTo(-6, .9 * h, -13.6, .22 * h, -20, .14 * h);
    ctx.closePath();
  }

  paintBody() {
    return LagoonFish.plate(ctx => {
      const h = this.height;
      const skin = ctx.createLinearGradient(-1, -h, 2, h);
      skin.addColorStop(0, this.ink(12, 54, 24));
      skin.addColorStop(.21, this.ink(1, 72, 43));
      skin.addColorStop(.44, this.ink(-5, 76, 62));
      skin.addColorStop(.66, this.ink(-10, 58, 68));
      skin.addColorStop(.85, this.ink(-19, 44, 80));
      skin.addColorStop(1, this.ink(12, 34, 50));
      this.outline(ctx);
      ctx.fillStyle = skin;
      ctx.fill();
      ctx.strokeStyle = this.ink(13, 46, 16, .84);
      ctx.lineWidth = .55;
      ctx.stroke();
      ctx.save();
      ctx.clip();
      this.markings(ctx);

      // Small overlapping scales catch a narrow band of light on the upper flank.
      for (let row = 0; row < 5; row++) {
        ctx.strokeStyle = this.ink(-18, 60, 91, row === 1 ? .40 : .22);
        ctx.lineWidth = .34;
        ctx.beginPath();
        for (let col = 0; col < 12; col++) {
          const x = -17 + 2.45 * col + (row % 2) * 1.15;
          const y = h * (-.55 + row * .235) + .62 * Math.sin(x * .2);
          ctx.moveTo(x, y - .59);
          ctx.quadraticCurveTo(x + 1.5, y, x + .12, y + .62);
        }
        ctx.stroke();
      }
      const shoulder = ctx.createRadialGradient(8, -.49 * h, 0, 8, -.49 * h, 12.5);
      shoulder.addColorStop(0, this.ink(-28, 77, 89, .47));
      shoulder.addColorStop(1, this.ink(-24, 55, 80, 0));
      ctx.fillStyle = shoulder;
      ctx.fillRect(-6, -h, 31, 2 * h);
      ctx.strokeStyle = "rgba(241,252,238,.64)";
      ctx.lineWidth = .54;
      ctx.beginPath();
      ctx.moveTo(-9, -.67 * h);
      ctx.quadraticCurveTo(3, -1.17 * h, 11.6, -.81 * h);
      ctx.stroke();
      ctx.restore();

      ctx.beginPath();
      ctx.moveTo(11.9, -.46 * h);
      ctx.bezierCurveTo(8.7, -.16 * h, 9.7, .35 * h, 13.1, .52 * h);
      ctx.strokeStyle = this.ink(14, 53, 26, .79);
      ctx.lineWidth = .72;
      ctx.stroke();
      const eyeY = -.24 * h;
      LagoonFish.oval(ctx, 16.7, eyeY, 2.28, 2.18, "#213b3d");
      LagoonFish.oval(ctx, 16.8, eyeY, 1.86, 1.73, "#edcf84");
      LagoonFish.oval(ctx, 17.17, eyeY + .05, 1.30, 1.43, "#10262a");
      LagoonFish.oval(ctx, 17.56, eyeY - .58, .54, .48, "#fff9e4");
    });
  }

  markings(ctx) {
    const h = this.height;
    const p = this.pattern;
    const dark = this.ink(22, 65, 24, .81);
    const accent = this.ink(p < .4 ? -42 : 38, 84, 74, .94);
    if (p < .28) {
      // A reflective lateral stripe and a contrasting red caudal patch.
      ctx.fillStyle = this.ink(136, 76, 50, .88);
      ctx.fillRect(-21, .03 * h, 21, .47 * h);
      for (const [dy, color, width] of [[.06, dark, 2.1], [-.055, accent, 1.55]]) {
        ctx.beginPath();
        ctx.moveTo(-20, .05 * h);
        ctx.bezierCurveTo(-9, dy * h, 4, (dy - .18) * h, 15, (dy - .1) * h);
        ctx.strokeStyle = color;
        ctx.lineWidth = width;
        ctx.stroke();
      }
    } else if (p < .54) {
      // Oblique bars taper at the belly.
      const bars = 3 + Math.floor(12 * (p - .28));
      for (let i = 0; i < bars; i++) {
        const x = -14 + i * (27 / bars);
        ctx.beginPath();
        ctx.moveTo(x + 2.9, -h);
        ctx.quadraticCurveTo(x - 1.9, -.20 * h, x - 1.6, .76 * h);
        ctx.quadraticCurveTo(x + 1.5, .38 * h, x + 5.3, -h);
        ctx.fillStyle = dark;
        ctx.fill();
        ctx.strokeStyle = this.ink(-28, 78, 84, .64);
        ctx.lineWidth = .55;
        ctx.stroke();
      }
    } else if (p < .77) {
      // A fine midline with pearl spots in staggered rows.
      ctx.beginPath();
      ctx.moveTo(-21, .12 * h);
      ctx.quadraticCurveTo(-1, -.02 * h, 12, .14 * h);
      ctx.strokeStyle = dark;
      ctx.lineWidth = 1.45;
      ctx.stroke();
      for (let i = 0; i < 17; i++) {
        const x = -16 + (i % 6) * 4.65 + 1.8 * (Math.floor(i / 6) % 2);
        const y = (-.53 + Math.floor(i / 6) * .43 + .12 * Math.sin(i * 5 + p * 19)) * h;
        LagoonFish.oval(ctx, x, y, 1.12, .82, dark);
        LagoonFish.oval(ctx, x + .22, y - .20, .79, .58, accent);
      }
    } else {
      // Pigment patches cross the back, separated by the silvery base coat.
      for (let i = 0; i < 5; i++) {
        const x = -17 + i * 6.8;
        const y = Math.sin(i * 3.8 + p * 11) * h * .30;
        ctx.fillStyle = i % 2 ? dark : this.ink(37, 83, 54, .94);
        ctx.beginPath();
        ctx.moveTo(x - 2, y - .78 * h);
        ctx.bezierCurveTo(x + 6, y - .46 * h, x + 3, y + .38 * h, x + .7, y + .53 * h);
        ctx.bezierCurveTo(x - 1.9, y + .49 * h, x - 4.2, y - .11 * h, x - 2, y - .78 * h);
        ctx.fill();
      }
    }
  }

  static oval(ctx, x, y, rx, ry, fill) {
    ctx.beginPath();
    ctx.ellipse(x, y, rx, ry, 0, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
  }

  paintDorsal() {
    return LagoonFish.plate(ctx => {
      const h = this.height;
      const sail = 2.4 + 8.3 * this.sail;
      const fin = ctx.createLinearGradient(2, -h - sail, -2, -h * .52);
      fin.addColorStop(0, this.ink(-35, 83, 79, .94));
      fin.addColorStop(.16, this.ink(20, 72, 40, .80));
      fin.addColorStop(.86, this.ink(4, 58, 56, .57));
      ctx.beginPath();
      ctx.moveTo(8, -.78 * h);
      ctx.quadraticCurveTo(5, -h - sail * .99, 1.2, -h - sail);
      ctx.bezierCurveTo(-1.5, -h - .39 * sail, -12, -.77 * h - sail, -17.5, -.46 * h);
      ctx.quadraticCurveTo(-8, -.49 * h, 8, -.78 * h);
      ctx.fillStyle = fin;
      ctx.fill();
      ctx.save();
      ctx.clip();
      ctx.lineWidth = .48;
      ctx.strokeStyle = this.ink(-16, 73, 84, .80);
      for (let i = 0; i < 8; i++) {
        const x = 7.8 - i * 3.1;
        ctx.beginPath();
        ctx.moveTo(x, -.56 * h);
        ctx.quadraticCurveTo(x - 2.7, -h, x - 6, -h - sail - 1);
        ctx.stroke();
      }
      ctx.restore();
      ctx.beginPath();
      ctx.moveTo(-1, .66 * h);
      ctx.quadraticCurveTo(-7, h + sail * .67, -16.8, h * .81);
      ctx.quadraticCurveTo(-12.4, h * .4, -12.7, h * .25);
      ctx.fillStyle = this.ink(16, 64, 59, .73);
      ctx.fill();
      if (this.sail > .60) {
        ctx.beginPath();
        ctx.moveTo(7, h * .65);
        ctx.quadraticCurveTo(6, h * 1.24, 1.8 - 3 * this.sail, h + 8 * this.sail);
        ctx.strokeStyle = this.ink(-14, 65, 81, .78);
        ctx.lineWidth = .83;
        ctx.stroke();
      }
    });
  }

  paintTail() {
    // The plate uses its own origin at the base of the tail.
    return LagoonFish.plate(ctx => {
      const l = this.tailLength;
      const h = 4.4 + 9.7 * this.tail;
      const notch = .10 + .52 * (1 - this.pattern);
      ctx.beginPath();
      ctx.moveTo(1.7, -1.2);
      ctx.bezierCurveTo(-.24 * l, -1, -.70 * l, -.94 * h, -l, -h);
      ctx.quadraticCurveTo(-.99 * l, -.74 * h, -l * (1 - notch), 0);
      ctx.quadraticCurveTo(-.91 * l, .50 * h, -.96 * l, .97 * h);
      ctx.bezierCurveTo(-.70 * l, .96 * h, -.26 * l, .8, 1.7, 1.2);
      ctx.closePath();
      const gradient = ctx.createLinearGradient(-l, 0, 1, 0);
      gradient.addColorStop(0, this.ink(-34, 82, 77, .98));
      gradient.addColorStop(.21, this.ink(13, 65, 39, .87));
      gradient.addColorStop(.56, this.ink(3, 73, 60, .75));
      gradient.addColorStop(1, this.ink(-7, 54, 43, .97));
      ctx.fillStyle = gradient;
      ctx.fill();
      ctx.strokeStyle = this.ink(8, 55, 37, .82);
      ctx.lineWidth = .48;
      ctx.stroke();
      ctx.clip();
      ctx.strokeStyle = this.ink(-26, 73, 84, .77);
      ctx.lineWidth = .46;
      for (let i = -4; i <= 4; i++) {
        ctx.beginPath();
        ctx.moveTo(0, i * .12);
        ctx.quadraticCurveTo(-l * .49, i * h * .078, -l * 1.03, i * h * .26);
        ctx.stroke();
      }
    });
  }

  static bite(timeSinceMeal) {
    const pulse = (t, duration) => t > 0 && t < duration ? Math.sin(Math.PI * t / duration) ** 2 : 0;
    return { jaw: pulse(timeSinceMeal, .30), gill: pulse(timeSinceMeal - .16, .40) };
  }

  pectoral(ctx, x, y, length, spread) {
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.bezierCurveTo(x - 2, y + 3.6 * spread, x - length * .82, y + 6.4 * spread, x - length, y + 5 * spread);
    ctx.quadraticCurveTo(x - length * .68, y + 1.2, x, y - .7);
    ctx.fillStyle = this.ink(-27, 68, 77, .68);
    ctx.fill();
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.lineTo(x - length * .85, y + 4.1 * spread);
    ctx.strokeStyle = this.ink(12, 56, 32, .78);
    ctx.lineWidth = .55;
    ctx.stroke();
  }

  draw(ctx, pose) {
    const { heading, phase, bank, effort, age, timeSinceMeal } = pose;
    const side = Math.cos(heading);
    const vertical = Math.sin(heading);
    const broadside = Math.abs(side);
    const sign = side < 0 ? -1 : 1;
    const growth = .54 + .46 * Math.min(1, age / 32);
    const scale = pose.scale * growth;
    const beat = Math.sin(phase);
    const { jaw, gill } = LagoonFish.bite(timeSinceMeal);
    const gain = pose.stroke;
    const swing = gain * (.49 + .65 * effort) * (1 + .26 * this.tail);
    const face = Math.max(0, Math.min(1, (.48 - broadside) / .40));
    const angle = sign * vertical * (.47 + .14 * broadside) - sign * bank * .105;
    ctx.save();
    ctx.translate(pose.x + side * jaw * 1.35 * scale, pose.y + vertical * jaw * .92 * scale);
    ctx.scale(scale, scale);
    ctx.imageSmoothingEnabled = true;
    if (face < 1) {
      ctx.save();
      ctx.globalAlpha *= 1 - face;
      ctx.rotate(angle);
      ctx.scale(sign * (.38 + .62 * broadside) * this.stretch, 1 - .10 * Math.abs(bank));
      const bend = (beat * 1.6 + bank * 2.3) * swing;
      ctx.save();
      ctx.translate(-19.1, bend);
      ctx.rotate((.26 * Math.sin(phase - .64) + bank * .17) * swing);
      ctx.scale(.91 + .09 * Math.cos(phase - .6) - .07 * Math.abs(bank), 1);
      LagoonFish.layer(ctx, this.fluke);
      ctx.restore();
      ctx.save();
      ctx.transform(1, 0, .042 * beat + bank * .035, .96 + .08 * effort, 0, 0);
      LagoonFish.layer(ctx, this.dorsal);
      ctx.restore();
      // A wave moves down the posterior flank. The eye and jaw remain still during a tail beat.
      const cuts = [-21, -16, -11, -6, 25.5];
      for (let i = 0; i < cuts.length - 1; i++) {
        const x = cuts[i], end = cuts[i + 1];
        const offset = u => bend * (Math.max(0, -u - 5) / 15) ** 2;
        const startY = offset(x);
        const shear = (offset(end) - startY) / (end - x);
        ctx.save();
        ctx.transform(1, shear, 0, 1, x, startY);
        const w = end - x + (i === cuts.length - 2 ? 0 : .16);
        ctx.drawImage(this.torso, (40 + x) * 4, 0, w * 4, 224, 0, -28, w, 56);
        ctx.restore();
      }
      this.pectoral(ctx, 8.4, this.height * .15,
        5.8 + this.sail * 4.7 + 1.3 * Math.cos(phase * .64), 1 + .30 * beat + .49 * jaw + .19 * Math.abs(bank));
      ctx.beginPath();
      ctx.moveTo(10.3, -.08 * this.height);
      ctx.quadraticCurveTo(8.6 - 1.8 * gill, .22 * this.height, 12.1, .45 * this.height);
      ctx.strokeStyle = this.ink(12, 48, 30, .44 + .40 * gill);
      ctx.lineWidth = .45 + .62 * gill;
      ctx.stroke();
      LagoonFish.oval(ctx, 22.4 + .67 * jaw, .09 * this.height + .68 * jaw, 1.65 + .52 * jaw,
        .33 + 1.68 * jaw, this.ink(8, 50, 20));
      ctx.restore();
    }
    if (face > 0) {
      ctx.save();
      ctx.globalAlpha *= face;
      ctx.rotate(bank * .18);
      const w = this.frontWidth, h = this.height;
      const headOn = vertical >= 0;
      this.pectoral(ctx, -.5 * w, 0, w * 1.77, .84 + .31 * beat);
      ctx.save();
      ctx.scale(-1, 1);
      this.pectoral(ctx, -.5 * w, 0, w * 1.77, .84 - .31 * beat);
      ctx.restore();
      ctx.beginPath();
      ctx.moveTo(-1.6, -h * .65);
      ctx.quadraticCurveTo(-2, -h - 4 - 5 * this.sail, -.4 + .7 * beat, -h - 4.5 * this.sail);
      ctx.lineTo(1.7, -h * .65);
      ctx.fillStyle = this.ink(-16, 62, 63, .85);
      ctx.fill();
      const light = ctx.createRadialGradient(-w * .32, -h * .28, 0, 0, 0, h);
      light.addColorStop(0, this.ink(-14, 67, 74));
      light.addColorStop(.61, this.ink(2, 63, 53));
      light.addColorStop(1, this.ink(14, 55, 29));
      LagoonFish.oval(ctx, 0, 0, w, h * .84, light);
      if (headOn) {
        for (const s of [-1, 1]) {
          LagoonFish.oval(ctx, s * w * .81, -h * .18, 1.06, 1.43, "#182d32");
          LagoonFish.oval(ctx, s * w * .83 + .18, -h * .18 - .44, .36, .34, "#fff3ca");
        }
        LagoonFish.oval(ctx, 0, h * .32, 1.2 + jaw, .45 + 1.28 * jaw, this.ink(9, 49, 22));
      } else {
        ctx.save();
        ctx.translate(0, h * .2);
        ctx.scale(.19 + .067 * beat, .75);
        ctx.rotate(-Math.PI / 2);
        LagoonFish.layer(ctx, this.fluke);
        ctx.restore();
      }
      ctx.restore();
    }
    ctx.restore();
    if (pose.crumb && timeSinceMeal < .17) {
      const progress = Math.max(0, timeSinceMeal / .17);
      const pull = progress * progress * (3 - 2 * progress);
      const mx = sign * (.38 + .62 * broadside) * this.stretch * (22.4 + .67 * jaw);
      const my = (.09 * this.height + .68 * jaw) * (1 - .10 * Math.abs(bank));
      const mouthX = pose.x + scale * (side * jaw * 1.35 + (1 - face) * (mx * Math.cos(angle) - my * Math.sin(angle)));
      const mouthY = pose.y + scale * (vertical * jaw * .92 + (1 - face) * (mx * Math.sin(angle) + my * Math.cos(angle))
        + face * this.height * .32);
      const x = pose.crumb.x + (mouthX - pose.crumb.x) * pull;
      const y = pose.crumb.y + (mouthY - pose.crumb.y) * pull;
      const radius = pose.scale * 2.2 * (1 - pull);
      LagoonFish.oval(ctx, x, y, radius, radius * .85, "#dfa75d");
      LagoonFish.oval(ctx, x - radius * .20, y - radius * .36, radius * .47, radius * .25, "#ffda8b");
    }
  }
}
