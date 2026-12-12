"use strict";

const seasons = {
  winter: t("Winter", "Zima"), spring: t("Spring", "Wiosna"),
  summer: t("Summer", "Lato"), autumn: t("Autumn", "Jesień"),
};

function describeHabitat(snapshot) {
  const panel = document.querySelector("#living");
  const habitat = snapshot.habitat;
  panel.hidden = !habitat;
  if (!habitat) return;
  const stock = source => habitat.patches.reduce((n, p) => n + (p[0] === source ? p[3] : 0), 0);
  const text = [
    seasons[habitat.season], t("Water ", "Woda ") + habitat.temperature.toLocaleString(locale) + " °C",
    t("Metabolism ", "Metabolizm ") + Math.round(100 * habitat.metabolism) + "%",
    t("Plankton ", "Plankton ") + stock("plankton") + "/15",
    t("Plants ", "Rośliny ") + stock("plants") + "/16",
  ];
  if (panel.dataset.summary !== text.join()) {
    panel.dataset.summary = text.join();
    panel.replaceChildren(...text.map(label => {
      const reading = document.createElement("span");
      reading.textContent = label;
      return reading;
    }));
  }
}

function drawHabitatFood(ctx, habitat, seconds) {
  ctx.save();
  for (const [source, x, y, units] of habitat.patches) {
    const px = x * 2 / 3, py = (27 + y * .79) * 320 / 330;
    if (source === "plants") {
      const base = 304;
      for (let i = -2; i <= 2; i++) {
        const dx = i * 6 + Math.sin(seconds * .75 + i + px) * 2;
        const top = py + Math.abs(i) * 4;
        ctx.fillStyle = units ? (i % 2 ? "#227466" : "#38a373") : "#235547";
        ctx.beginPath();
        ctx.moveTo(px, base);
        ctx.quadraticCurveTo(px + dx - 7, base - 20, px + dx, top);
        ctx.quadraticCurveTo(px + dx + 2, base - 12, px, base);
        ctx.fill();
      }
    }
    for (let i = 0; i < units; i++) {
      const a = i * 2.4 + seconds * .34;
      const gx = px + Math.cos(a) * (i * 2), gy = py + Math.sin(a) * (i * 1.7);
      LagoonFish.oval(ctx, gx, gy, 3.8, 3.8, "rgba(142,247,153,.16)");
      LagoonFish.oval(ctx, gx, gy, 1.6, 1.4, source === "plants" ? "#b3ea78" : "#79f3d9");
    }
  }
  ctx.restore();
}
