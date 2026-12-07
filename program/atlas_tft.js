// Load after web/ryby.js in a build-time browser and export the returned canvas as web/ryby-tft.png.
function makeTftAtlas() {
  const sheet = document.createElement("canvas");
  sheet.width = 16 * 72;
  sheet.height = 48 * 46;
  const ctx = sheet.getContext("2d");
  let row = 0;
  for (const body_depth of [.2, .52, .85]) {
    for (const fin_span of [.25, .83]) {
      for (const tail of [.30, .79]) {
        for (const pattern of [.16, .43, .64, .85]) {
          const art = new LagoonFish({ hue: .53, length: .5, body_depth, fin_span, tail, pattern });
          for (let frame = 0; frame < 16; frame++) {
            art.draw(ctx, { x: 72 * frame + 36, y: 46 * row + 23, scale: .75, age: 48, bank: 0,
              heading: frame === 12 ? Math.PI / 2 : frame === 13 ? -Math.PI / 2 : 0,
              phase: frame % 6 * Math.PI / 3, effort: frame >= 6 && frame < 12 ? .85 : .22,
              stroke: frame >= 6 && frame < 12 ? 1.65 : .72, timeSinceMeal: frame === 14 ? .15 : frame === 15 ? .35 : Infinity });
          }
          row++;
        }
      }
    }
  }
  return sheet;
}
