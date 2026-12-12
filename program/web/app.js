"use strict";

const field = selector => document.querySelector(selector);
const tank = field("#tank");
const tankDescription = tank.getAttribute("aria-label");
const context = tank.getContext("2d");
const form = field("#settings");
const save = field("#save");
const feed = field("#feed");
const invite = field("#invite");
const weatherMode = field("#weather-mode");
const fishSelect = field("#fish-select");
const portrait = field("#fish-portrait");
const portraitContext = portrait.getContext("2d");
const width = 720;
const height = 330;
const motions = new Map();
const positions = new Map();
const coloredFrames = new Map();
const reducedMotion = matchMedia("(prefers-reduced-motion: reduce)");
const displayOnly = new URLSearchParams(location.search).get("widok") === "akwarium";
const watching = document.body.classList.contains("watch");
const dashboard = watching || location.pathname === "/hdmi";
const checkpoint = field("#checkpoint");
let manualSave = false;
document.body.classList.toggle("display-only", displayOnly);
document.body.classList.toggle("dashboard", dashboard);
if (dashboard && !watching) {
  const link = field("#display-link");
  link.textContent = t("Full panel", "Pełny panel");
  link.href = "/?lang=" + language;
}
const spriteSheet = new Image();
spriteSheet.src = "/nori.png";
const lagoon = new Image();
lagoon.src = "/laguna.png";
const currents = new Image();
currents.src = "/laguna-ruch.png";
const beams = new Image();
beams.src = "/laguna-promienie.png";
const signSheet = new Image();
signSheet.src = "/laguna-tablica.png";
let nightSprites;
let nightCurrents;
let nightLagoon;
let ambientLagoon;
let castleWalls;
let landscape;
let asciiArt;
let lighting;
let artwork;
let state;
let sampledAt = 0;
let sampledMotion = null;
let interpolationMs = 165;
let initialized = false;
let selected;
let selectedRecord;
let previousCounts = "";
let previousOptions = "";
let previousOffspring = "";
let previousDeaths = "";
let previousNetwork = "";
let saving = false;
let feeding = false;
let inviting = false;
let detailedTank = false;

function resizeTank() {
  const density = detailedTank ? Math.min(2, Math.max(1, Math.ceil(tank.clientWidth * devicePixelRatio / 480))) : 1;
  if (tank.width !== 480 * density) {
    tank.width = 480 * density;
    tank.height = 320 * density;
  }
}
new ResizeObserver(resizeTank).observe(tank);

const names = {
  hue: t("Hue", "Kolor"), length: t("Body length", "Długość ciała"), tail: t("Tail size", "Wielkość ogona"),
  pattern: t("Pattern", "Wzór"), curiosity: t("Curiosity", "Ciekawość"), schooling: t("Sociability", "Stadność"), boldness: t("Boldness", "Śmiałość"),
  body_depth: t("Body depth", "Wysokość ciała"), fin_span: t("Dorsal fin height", "Wysokość płetwy grzbietowej"),
};
const sources = { founder: t("founder", "ryba założycielska"), pair: t("pair in the tank", "para w akwarium"), bank: t("gene bank", "rezerwa genów") };
const deathCauses = { age: t("old age", "starość"), hunger: t("starvation", "głód"), exhaustion: t("exhaustion near the shark", "wyczerpanie przy rekinie") };
const weatherLabels = { clear: t("Clear", "Bezchmurnie"), cloudy: t("Partly cloudy", "Lekkie zachmurzenie"), storm: t("Storm", "Burza"),
  no_significant_cloud: t("No significant clouds", "Brak istotnego zachmurzenia"), broken: t("Mostly cloudy", "Duże zachmurzenie"), overcast: t("Overcast", "Całkowite zachmurzenie"),
  rain: t("Rain", "Deszcz"), drizzle: t("Drizzle", "Mżawka"), snow: t("Snow", "Śnieg"), sleet: t("Sleet", "Deszcz ze śniegiem"), ice: t("Ice pellets", "Opad lodowy"),
  freezing_rain: t("Freezing rain", "Marznący deszcz"), freezing_drizzle: t("Freezing drizzle", "Marznąca mżawka"), blowing_snow: t("Blowing snow", "Zamieć śnieżna"),
  precip: t("Precipitation", "Opad o nieokreślonym rodzaju"), fog: t("Fog", "Mgła"), mist: t("Mist", "Zamglenie"), near_storm: t("Storm near the station", "Burza w pobliżu stacji"),
  unknown_sky: t("Cloud cover unavailable", "Brak danych o zachmurzeniu") };
const stationTime = new Intl.DateTimeFormat(locale, { timeZone: "Europe/Warsaw",
  day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" });
const percent = value => Math.round(value * 100) + "%";
const energySpent = value => value.toLocaleString(locale, { maximumFractionDigits: 2 });
const degree = value => Math.round(value * 359) + "°";
const formatTrait = (key, value) => key === "hue" ? degree(value) : percent(value);
const fishName = fish => fish.name ? fish.name + " · #" + fish.id : "#" + fish.id;
const nodeLabels = { "-6": t("Escape", "Ucieczka"), "-5": t("Threat", "Zagrożenie"), "-4": t("Hunger", "Głód"), "-3": t("Food", "Pokarm"), "-2": t("Hunger × food", "Głód × pokarm"), "-1": t("Neighbours", "Sąsiedzi"),
  "0": t("Exploration", "Eksploracja"), "1": t("Foraging", "Żerowanie"), "2": t("Shoal", "Ławica") };
const weatherNodes = { "-5": t("Turbulence", "Wzburzenie wody"), "-6": t("Dive", "Zejście głębiej"), "-7": t("Castle access", "Dostęp do zamku"), "-8": t("Shelter", "Kryjówka"),
  "-9": t("Curiosity", "Ciekawość"), "-10": t("Sociability", "Stadność"), "-11": t("Boldness", "Śmiałość"), "-12": t("Effort", "Wysiłek ruchu"),
  "-13": t("Agility", "Zwrotność ciała"), "-14": t("Matuzale proximity", "Bliskość Matuzale"), "-15": t("Rest", "Odpoczynek"), "-16": t("Burst", "Zryw"), "-17": t("Observation", "Obserwacja"),
  "-18": t("Recovery", "Potrzeba odpoczynku"), "-19": t("Post-meal excitement", "Pobudzenie po posiłku"), "-20": t("Interest", "Zainteresowanie"), "-21": t("Startle", "Spłoszenie") };
const neuronName = id => (state?.weather && weatherNodes[id]) || nodeLabels[id] || "Neuron " + id;
const deathCause = cause => state?.weather && cause === "exhaustion" ? t("exhaustion in rough water", "wyczerpanie we wzburzonej wodzie") : deathCauses[cause];
const shortTime = iso => {
  const [date, clock] = iso.split("T");
  return date.slice(8, 10) + "." + date.slice(5, 7) + " · " + clock.slice(0, 5);
};

function setText(node, value) {
  const text = String(value);
  if (node.textContent !== text) node.textContent = text;
}

function element(tag, value, className) {
  const node = document.createElement(tag);
  if (value !== undefined) node.textContent = value;
  if (className) node.className = className;
  return node;
}

function message(text, error = false) {
  const node = field("#message");
  setText(node, text);
  node.dataset.error = String(error);
}

async function request(path, body) {
  if (watching && body !== undefined) throw new Error(t("View only", "Tylko podgląd"));
  const options = body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  };
  const response = await fetch(path, { ...options, cache: "no-store" });
  const result = await response.json();
  if (!response.ok) throw new Error(translated(result.error) || t("No response from server.", "Serwer nie odpowiedział."));
  return result;
}

function dimCanvas(canvas, sign) {
  const paint = canvas.getContext("2d");
  const pixels = paint.getImageData(0, 0, canvas.width, canvas.height);
  const rgb = pixels.data;
  for (let i = 0; i < rgb.length; i += 4) {
    let glow = 0;
    if (sign) {
      const x = (i / 4 % canvas.width - sign.x - 35) / 43;
      const y = (Math.floor(i / 4 / canvas.width) - sign.y - 13) / 27;
      glow = Math.exp(-2 * (x * x + y * y));
    }
    rgb[i] = rgb[i] * 0.30 + 16 * glow;
    rgb[i + 1] = rgb[i + 1] * 0.37 + 24 * glow;
    rgb[i + 2] = rgb[i + 2] * 0.44 + 14 * glow;
  }
  paint.putImageData(pixels, 0, 0);
}

function nightCopy(source, sign) {
  const copy = document.createElement("canvas");
  copy.width = source.width;
  copy.height = source.height;
  copy.getContext("2d").drawImage(source, 0, 0);
  dimCanvas(copy, sign);
  return copy;
}

Promise.all([request("/nori.json"), spriteSheet.decode()]).then(([data]) => {
  nightSprites = nightCopy(spriteSheet);
  artwork = data;
}).catch(() => {
  message(t("Could not load Nori artwork.", "Nie udało się wczytać oryginalnych rysunków Nori."), true);
});
Promise.all([request("/laguna.json"), currents.decode(), lagoon.decode(), beams.decode()]).then(([data]) => {
  nightCurrents = nightCopy(currents);
  nightLagoon = nightCopy(lagoon, data.sign);
  if (data.light) {
    lighting = new LagoonLight(data.light, 480, beams);
    ambientLagoon = lighting.background(lagoon);
  }
  landscape = data;
  const rows = data.ascii_fish?.pixels;
  if (rows?.length) {
    asciiArt = document.createElement("canvas");
    asciiArt.width = rows[0].length;
    asciiArt.height = rows.length;
    const ink = asciiArt.getContext("2d");
    for (const [y, row] of rows.entries()) {
      for (let x = 0; x < row.length; x++) {
        if (row[x] === "0") continue;
        ink.fillStyle = row[x] === "2" ? "#ffe8a1" : "#a0f6dc";
        ink.fillRect(x, y, 1, 1);
      }
    }
  }
}).catch(() => {
  message(t("Could not load lagoon artwork.", "Nie udało się wczytać grafiki laguny."), true);
});

function fillSettings(settings) {
  const eco = field("#eco-settings");
  eco.hidden = eco.disabled = !Object.hasOwn(settings, "ecosystem");
  for (const [name, value] of Object.entries(settings)) {
    const input = form.elements.namedItem(name);
    if (!input) continue;
    if (input.type === "checkbox") input.checked = value;
    else input.value = value;
  }
}

function updateCohorts() {
  const version = state.cohorts.map(item => item.generation + ":" + item.count).join(",");
  if (version === previousCounts) return;
  previousCounts = version;
  field("#cohorts").replaceChildren(...state.cohorts.map(cohort => {
    const row = element("tr");
    row.append(...[
      "G" + cohort.generation, cohort.count, percent(cohort.curiosity),
      percent(cohort.schooling), percent(cohort.length), percent(cohort.tail),
      cohort.neurons.toLocaleString(locale),
    ].map(value => element("td", value)));
    return row;
  }));
}

function updateBirthLists() {
  const options = state.fish.map(fish => fish.id + ":" + fish.visible).join(",");
  if (previousOptions !== options) {
    previousOptions = options;
    const placeholder = element("option", t("Choose a fish", "Wybierz rybę"));
    placeholder.value = "";
    fishSelect.replaceChildren(placeholder, ...state.fish.map(fish => {
      const option = element("option", fishName(fish) + " · G" + fish.generation
        + (fish.visible ? "" : t(" · out of view", " · poza akwarium")));
      option.value = fish.id;
      return option;
    }));
    fishSelect.value = selected ? String(selected) : "";
  }
  const latest = state.recent.map(item => item.id).join(",");
  if (latest === previousOffspring) return;
  previousOffspring = latest;
  const records = state.recent.slice(0, 5).map(item => {
    const li = element("li");
    const changed = Object.keys(item.mutations).length;
    const label = "#" + item.id + " · G" + item.generation + (changed ? t(" · mutations ", " · mutacje ") + changed : "")
      + (item.source === "bank" ? t(" · gene bank", " · z rezerwy") : "");
    const button = element("button", label);
    button.addEventListener("click", () => chooseFish(item.id));
    li.append(button);
    return li;
  });
  field("#newborns").replaceChildren(...records);
}

function updateDeaths() {
  const latest = state.recent_deaths.map(item => item.id).join(",");
  if (latest !== previousDeaths) {
    previousDeaths = latest;
    field("#recent-deaths").replaceChildren(...state.recent_deaths.slice(0, 5).map(item => {
      const li = element("li");
      const button = element("button", fishName(item) + " · G" + item.generation + " · " + deathCause(item.cause));
      button.addEventListener("click", () => chooseFish(item.id));
      li.append(button);
      return li;
    }));
  }
  if (selectedRecord && !selectedRecord.death && state.recent_deaths.some(item => item.id === selected)) {
    chooseFish(selected);
  }
}

function updateVisit() {
  const active = state.visitor.active;
  const summary = active || state.visitor.last;
  field(".visit-status").dataset.active = String(Boolean(active));
  setText(field("#visit-label"), active ? t("Matuzale is here", "Matuzale w akwarium") : t("Matuzale is away", "Matuzale poza akwarium"));
  const label = summary ? (active ? t("Visit ", "Wizyta ") : t("Last visit ", "Poprzednia wizyta ")) + summary.id : "";
  const reactions = !summary ? "" : t(" · noticed ", " · zauważyły ") + summary.seen + (state.weather
    ? t(" · dived ", " · schodziły głębiej ") + summary.fled + t(" · headed to the castle ", " · kierowały się do zamku ") + summary.hid
    : t(" · fled ", " · uciekały ") + summary.fled + t(" · ate ", " · jadły ") + summary.ate);
  setText(field("#visit-reactions"), label + reactions);
  invite.hidden = !state.weather && state.mode !== "demo";
  invite.disabled = inviting || Boolean(active);
}

function updatePanel() {
  const weather = state.weather;
  describeHabitat(state);
  setText(field("#mode"), weather ? (state.mode === "demo" ? t("Weather demo · 22 seconds per day · ", "Demo pogody · doba w 22 sekundy · ") : t("Real time · ", "Czas rzeczywisty · "))
    + (weather.learning === "fixed" ? t("weights frozen", "zamrożone wagi za życia") : t("learning enabled", "uczenie włączone"))
    : state.mode === "demo" ? t("Demo · 22 seconds per day", "Tryb testowy · doba w 22 sekundy") : t("Real time · Europe/Warsaw", "Czas rzeczywisty · Europe/Warsaw"));
  field("#weather-panel").hidden = !weather;
  field(".hdmi-weather").hidden = !dashboard || !weather;
  if (weather) {
    if (!weatherMode.disabled) weatherMode.value = weather.mode;
    setText(field("#weather-phase"), weatherLabels[weather.phase]);
    const station = weather.station;
    field("#station-observation").hidden = !station;
    if (station) {
      const notes = [];
      if (!station.fresh) notes.push(t("simulated weather", "pogoda symulowana"));
      if (station.at != null) notes.push((station.fresh ? t("observation ", "pomiar ") : t("last observation ", "ostatni pomiar ")) + stationTime.format(station.at * 1000));
      if (station.temp != null) notes.push(station.temp.toLocaleString(locale) + " °C");
      if (station.wind_kt != null) notes.push(t("wind ", "wiatr ") + Math.round(station.wind_kt * 1.852) + " km/h");
      if (station.retrying) notes.push(t("reconnecting", "ponawianie połączenia"));
      else if (!station.at) notes.push(t("fetching observation", "pobieranie obserwacji"));
      setText(field("#station-details"), notes.length ? " · " + notes.join(" · ") : "");
    }
    setText(field("#weather-metrics"), t("Deep ", "W głębi ") + weather.deep + t(" · Inside the castle ", " · W zamku ")
      + weather.inside + "/" + weather.capacity + t(" · Pellets ", " · Okruchy ") + state.food.length);
    if (dashboard) {
      setText(field("#hdmi-weather-name"), weatherLabels[weather.phase]);
      setText(field("#hdmi-weather-source"), station ? field("#station-observation").textContent
        : weather.mode === "auto" ? t("Automatic simulated weather", "Automatyczna pogoda w symulacji") : t("Manual weather", "Pogoda ustawiona ręcznie"));
      setText(field("#hdmi-weather-counts"), field("#weather-metrics").textContent);
    }
  }
  updateStorage(state.storage);
  setText(field("#population"), state.population);
  setText(field("#present"), state.present === state.population ? "" : t("In view ", "W kadrze ") + state.present);
  setText(field("#bounds"), state.bounds.join("–"));
  setText(field("#generation"), "G" + state.cohorts.at(-1).generation);
  setText(field("#clock"), shortTime(state.clock));
  setText(field("#next-feed"), shortTime(state.next_feed));
  setText(field("#births"), state.births);
  setText(field("#deaths"), state.deaths);
  setText(field("#mutants"), state.mutants);
  setText(field("#rescues"), state.rescues);
  setText(field("#feed-count"), state.automatic_feeds);
  setText(field("#topologies"), state.network_growths);
  setText(field("#inherited-learning"), state.inherited_learning);
  if (!initialized) {
    if (!watching) fillSettings(state.settings);
    initialized = true;
    const requested = Number(new URLSearchParams(location.search).get("fish"));
    const first = state.fish.find(fish => fish.id === requested) || state.fish.find(fish => fish.visible);
    if (first && !dashboard) chooseFish(first.id);
  }
  if (!dashboard) {
    updateCohorts();
    updateBirthLists();
    updateDeaths();
    updateVisit();
    updateSelectedStatus();
    showFamily(state, selectedRecord);
    updateNetwork();
  }
  if (!state.storage_ok) message(t("Save failed. Retrying.", "Błąd zapisu. Akwarium ponawia próbę."), true);
}

const savedTime = new Intl.DateTimeFormat(locale, { timeZone: "Europe/Warsaw", day: "2-digit", month: "2-digit",
  hour: "2-digit", minute: "2-digit", second: "2-digit" });
function updateStorage(storage) {
  if (!storage) return;
  const status = field("#storage-state");
  status.classList.toggle("storage-error", !storage.ok);
  setText(status, storage.ok ? t("Saving normally", "Zapis działa") : t("Save error · retrying", "Błąd zapisu · ponawianie"));
  setText(field("#storage-last"), storage.last ? savedTime.format(storage.last.at * 1000) : t("No save yet", "Brak zapisu"));
  setText(field("#storage-next-label"), storage.ok ? t("Next autosave", "Następny autozapis") : t("Next attempt", "Kolejna próba"));
  setText(field("#storage-next"), savedTime.format(Math.round(storage.next_at) * 1000));
  const interval = storage.interval >= 60 ? storage.interval / 60 + " min" : storage.interval + " s";
  setText(field("#storage-interval"), t("Autosaves every ", "Autozapis co ") + interval + t(" in real time.", " czasu rzeczywistego."));
  checkpoint.disabled = manualSave;
}

checkpoint.addEventListener("click", async () => {
  manualSave = true;
  checkpoint.disabled = true;
  try {
    updateStorage(await request("/api/save", {}));
  } catch (error) {
    setText(field("#storage-state"), error.message);
  } finally {
    manualSave = false;
    checkpoint.disabled = !state;
  }
});

function updateSelectedStatus() {
  if (!selectedRecord) return;
  const status = field("#live-fish");
  const fish = state?.fish.find(item => item.id === selected);
  const familiarity = field("#shark-observation");
  if (familiarity) {
    familiarity.hidden = !fish?.shark_visits_seen;
    if (!familiarity.hidden) {
      setText(familiarity, t("Matuzale visits noticed ", "Zauważone wizyty Matuzale ") + fish.shark_visits_seen
        + t(" · familiarity ", " · oswojenie ") + percent(fish.shark_familiarity));
    }
  }
  const sign = field("#sign-observation");
  if (sign) {
    sign.hidden = fish?.sign_visits == null;
    if (!sign.hidden) {
      setText(sign, t("Visits to the sign ", "Odwiedziny przy tablicy ") + fish.sign_visits
        + t(" · light novelty ", " · nowość światła ") + percent(fish.sign_novelty));
    }
  }
  if (status) setText(status, fish ? (fish.visible || state.weather ? translated(fish.action) : t("Out of view", "Poza akwarium"))
    + t(" · energy ", " · energia ") + percent(fish.energy) + t(" · meals ", " · posiłki ") + fish.meals
    + t(" · spent ", " · zużyto ") + energySpent(fish.spent) + t(" pts", " pkt")
    + (fish.effort == null ? "" : t(" · effort ", " · wysiłek ") + percent(fish.effort) + t(" · agility ", " · zwrotność ") + percent(fish.agility))
    + (fish.fatigue == null ? "" : t(" · fatigue ", " · zmęczenie ") + percent(fish.fatigue))
    + (fish.fear > 0.07 ? " · alarm " + percent(fish.fear) : "")
    + t(" · neurons ", " · neurony ") + fish.neurons + t(" · connections ", " · połączenia ") + fish.links
    + t(" · changed during life ", " · zmienione za życia ") + fish.learned : "");
}

function updatePlaceMemory() {
  const region = field("#place-memory");
  const current = state?.network?.id === selected ? state.network : null;
  const memory = selectedRecord && (current?.place_memory || selectedRecord.death?.place_memory);
  region.hidden = !memory;
  if (!memory) return;
  const cells = region.querySelectorAll("tbody td");
  for (const [index, value] of memory.weights.entries()) {
    const cell = cells[index];
    const bar = cell.querySelector("meter");
    if (bar.value !== value) bar.value = value;
    setText(cell.querySelector("span"), percent(value));
  }
  const places = [t("upper left", "w górnym lewym"), t("upper middle", "w górnym środkowym"), t("upper right", "w górnym prawym"),
    t("lower left", "w dolnym lewym"), t("lower middle", "w dolnym środkowym"), t("lower right", "w dolnym prawym")];
  const note = memory.preferred == null ? t("No remembered feeding spots yet.", "Brak utrwalonego żerowiska.")
    : t("Strongest association · ", "Najsilniejsze skojarzenie ") + places[memory.preferred] + t(" region.", " rejonie.")
      + (memory.recalling && !selectedRecord.death ? t(" Returning to a remembered spot.", " Ryba wraca na zapamiętane żerowisko.") : "");
  setText(field("#memory-note"), note);
}

function updateNetwork() {
  updatePlaceMemory();
  const detail = field("#network-detail");
  if (!selectedRecord) {
    detail.hidden = true;
    return;
  }
  const data = state?.network?.id === selected ? state.network
    : selectedRecord.death?.network || selectedRecord.network;
  detail.hidden = !data;
  if (!data || !detail.open) return;
  setText(field("#network-baseline"), state?.weather ? t("Base weight", "Waga bazowa") : t("At birth", "Przy narodzinach"));
  setText(field("#network-when"), selectedRecord.death ? t("At death", "Przy śmierci") : t("Now", "Teraz"));
  const signature = selected + "/" + data.links.map(([from, to]) => from + ">" + to).join(",");
  const body = field("#network-links");
  if (signature !== previousNetwork) {
    previousNetwork = signature;
    body.replaceChildren(...data.links.map(([source, target], i) => {
      const row = element("tr");
      row.append(element("td", neuronName(source) + " → " + neuronName(target)),
        element("td", data.birth_weights[i].toFixed(3)), element("td"));
      return row;
    }));
  }
  data.links.forEach((edge, i) => {
    const weight = edge[2];
    const delta = Math.round((weight - data.birth_weights[i]) * 1000);
    const mark = delta > 0 ? "↑ " : delta < 0 ? "↓ " : "";
    setText(body.rows[i].cells[2], mark + weight.toFixed(3));
  });
}

function showFish(record) {
  selectedRecord = record;
  const title = element("strong", fishName(record) + " · G" + record.generation);
  const parents = record.parents.length
    ? t("Parents ", "Rodzice ") + record.parents.map(id => "#" + id).join(t(" and ", " i ")) + " · " + sources[record.source]
    : t("Founder", "Ryba założycielska");
  const traits = element("p", undefined, "fish-traits");
  for (const [key, name] of Object.entries(names)) {
    if (record.traits[key] !== undefined) traits.append(element("span", name + " " + formatTrait(key, record.traits[key])));
  }
  const activity = element("p", "", "muted");
  activity.id = "live-fish";
  const sign = element("p", "", "muted");
  sign.id = "sign-observation";
  const familiarity = element("p", "", "muted");
  familiarity.id = "shark-observation";
  familiarity.hidden = true;
  const rows = Object.entries(record.mutations).map(([name, changes]) => {
    if (name === "synapse") {
      if (changes.length === 4) {
        return neuronName(changes[0]) + " → " + neuronName(changes[1])
          + " (" + changes[2].toFixed(2) + " → " + changes[3].toFixed(2) + ")";
      }
      return t("Connection ", "Połączenie ") + changes[0] + " " + changes[1].toFixed(2) + " → " + changes[2].toFixed(2);
    }
    if (name === "topology") {
      if (changes.kind === "neuron") {
        return t("New ", "Nowy ") + neuronName(changes.node).toLowerCase() + t(" between “", " między „") + neuronName(changes.from)
          + t("” and “", "” i „") + neuronName(changes.to) + "”";
      }
      if (changes.kind === "rewire") {
        return t("Rewired input “", "Przepięto wejście „") + neuronName(changes.to) + t("” from “", "” z „") + neuronName(changes.old_from)
          + t("” to “", "” na „") + neuronName(changes.from) + "”";
      }
      return t("New connection ", "Nowe połączenie ") + neuronName(changes.from) + " → " + neuronName(changes.to);
    }
    return names[name] + " " + formatTrait(name, changes[0]) + " → " + formatTrait(name, changes[1]);
  });
  const info = field("#fish-info");
  info.replaceChildren(title, element("p", parents, "muted"), traits, activity, sign, familiarity);
  if (record.death) {
    info.append(element("p", t("Death · ", "Zgon · ") + deathCause(record.death.cause) + " · " + shortTime(record.death.at)
      + t(" · meals ", " · posiłki ") + record.death.meals + t(" · spent ", " · zużyto ") + energySpent(record.death.spent) + t(" pts", " pkt"), "muted"));
  }
  if (rows.length) info.append(element("p", t("Mutations · ", "Nowe mutacje · ") + rows.join(" · ")));
  if (record.inherited_learning?.length) {
    const ids = [...new Set(record.inherited_learning.map(link => "#" + link[2]))];
    info.append(element("p", t("Weights learned by parents · ", "Wagi zmienione za życia rodziców · ") + record.inherited_learning.length
      + t(" from ", " po ") + ids.join(t(" and ", " i ")), "muted"));
  }
  updateSelectedStatus();
  updateNetwork();
}

async function chooseFish(identifier) {
  selected = identifier;
  selectedRecord = undefined;
  showFamily(state, null);
  updateNetwork();
  fishSelect.value = String(identifier);
  field("#fish-info").replaceChildren(element("p", t("Loading family history…", "Odczyt rodowodu…"), "muted"));
  try {
    const result = await request("/api/birth?id=" + identifier);
    if (selected === identifier) showFish(result);
  } catch (error) {
    if (selected === identifier) {
      field("#fish-info").replaceChildren(element("p", error.message, "muted"));
    }
  }
}

function interpolated(motion, time) {
  const fraction = Math.min(1, Math.max(0, (time - motion.start) / motion.duration));
  const { from, to } = motion;
  const turn = Math.atan2(Math.sin(to.heading - from.heading), Math.cos(to.heading - from.heading));
  return {
    x: from.x + (to.x - from.x) * fraction,
    y: from.y + (to.y - from.y) * fraction,
    heading: from.heading + turn * fraction,
  };
}

function updateMotions(fish, seconds, now = performance.now()) {
  const delta = sampledMotion === null ? 0 : (seconds - sampledMotion) * 1000;
  const continuous = sampledAt > 0 && now - sampledAt < 1200 && delta >= 0 && delta < 1200;
  // Repeated reads can land on the same model tick. Keep its in-flight movement.
  if (continuous && delta === 0) return;
  interpolationMs = continuous ? Math.max(75, Math.min(600, now - sampledAt)) : 165;
  sampledAt = now;
  sampledMotion = seconds;
  const live = new Set(fish.map(item => item.id));
  for (const id of motions.keys()) {
    if (!live.has(id)) {
      motions.delete(id);
      coloredFrames.delete(id);
    }
  }
  for (const item of fish) {
    const old = motions.get(item.id);
    const from = old && continuous && !reducedMotion.matches ? interpolated(old, now) : item;
    const phase = old && continuous ? finPhase(old, now) : item.id;
    const turn = old && continuous ? item.heading - old.to.heading : 0;
    const steering = Math.atan2(Math.sin(turn), Math.cos(turn)) / Math.max(.15, delta * .003);
    const rawBank = Math.max(-1, Math.min(1, steering));
    const art = item.traits.body_depth === undefined ? null : old?.art ?? new LagoonFish(item.traits);
    const speed = Math.min(120, item.speed ?? 48);
    const cadence = { perched: .3, settling: .60, drift: .50, watch: .61 }[item.locomotion] ?? 1;
    const bank = art && old && continuous ? .34 * old.bank + .66 * rawBank : rawBank;
    const acceleration = old && continuous ? Math.max(0, (speed - old.to.speed) / (delta * .095)) : 0;
    const burst = Math.min(1, Math.max(acceleration, item.locomotion === "dart" ? .72 : 0,
      continuous && old ? old.burst * Math.exp(-delta / 300) : 0));
    const frequency = art ? cadence * (3.4 + speed * .065 + burst * 2.4) * (1.12 - .24 * item.traits.tail)
      : 2.2 + .066 * speed + Math.abs(bank) * 1.9;
    const fromTime = old && continuous && !reducedMotion.matches ? motionTime(old, now) : seconds;
    motions.set(item.id, { from, to: item, start: now, duration: interpolationMs, phase, frequency,
      bank, burst, cadence, art, fromTime, toTime: seconds });
  }
}

function motionTime(motion, now) {
  const progress = Math.max(0, Math.min(1, (now - motion.start) / motion.duration));
  return motion.fromTime + (motion.toTime - motion.fromTime) * progress;
}

function finPhase(motion, time) {
  return motion.phase + Math.min(motion.duration, Math.max(0, time - motion.start)) * motion.frequency / 1000;
}

const water = document.createElement("canvas");
water.width = width;
water.height = height;
const backdrop = water.getContext("2d");
const blue = backdrop.createLinearGradient(0, 0, width * 0.65, height);
blue.addColorStop(0, "#205267");
blue.addColorStop(0.4, "#133f51");
blue.addColorStop(1, "#0c2936");
backdrop.fillStyle = blue;
backdrop.fillRect(0, 0, width, height);
const light = backdrop.createRadialGradient(172, 2, 7, 172, 2, 360);
light.addColorStop(0, "rgba(139,221,219,0.26)");
light.addColorStop(1, "rgba(139,221,219,0)");
backdrop.fillStyle = light;
backdrop.fillRect(0, 0, width, height);
backdrop.lineWidth = 1;
backdrop.strokeStyle = "rgba(189,245,231,0.075)";
for (let i = 0; i < 7; i++) {
  const y = 18 + i * 46;
  backdrop.beginPath();
  backdrop.moveTo(0, y);
  backdrop.bezierCurveTo(205, y - 42, 445, y + 35, width, y - 10);
  backdrop.stroke();
}
backdrop.fillStyle = "rgba(177,230,226,0.16)";
for (let i = 0; i < 46; i++) {
  const x = (47 + 131 * i + i * i * 23) % width;
  const y = (89 + 57 * i + i * i * 3) % height;
  backdrop.beginPath();
  backdrop.arc(x, y, 0.45 + (i % 4) * 0.19, 0, Math.PI * 2);
  backdrop.fill();
}

function drawGenericFish(fish, position, now, lagoonScene, night) {
  const { traits } = fish;
  const growth = 0.54 + 0.46 * Math.min(1, fish.age / 32);
  const length = (0.82 + 0.35 * traits.length) * growth;
  const tailSize = 0.75 + 0.72 * traits.tail;
  const tick = reducedMotion.matches ? 0 : now * 0.009;
  const tail = 5.1 * Math.sin(tick + fish.id * 0.83);
  const hue = Math.round(traits.hue * 359);
  const lightness = level => Math.round(level * (night ? 0.38 : 1)) + "%";
  const sceneScaleY = 0.79 * 320 / height;
  if (lagoonScene && lighting) {
    const vertical = Math.max(9, Math.abs(tail) + 7 * tailSize) * growth;
    const extent = 26 * length * Math.abs(Math.sin(position.heading)) + vertical * Math.abs(Math.cos(position.heading));
    position.y = Math.max(position.y, Math.ceil(lighting.fishTop + sceneScaleY * extent));
  }
  context.save();
  context.translate(position.x, position.y);
  if (lagoonScene) context.scale(480 / width, sceneScaleY);
  if (fish.id === selected) {
    context.strokeStyle = "#d8fff3";
    context.lineWidth = 1.2;
    context.beginPath();
    context.arc(0, 0, 26 * growth, 0, Math.PI * 2);
    context.stroke();
  }
  context.rotate(position.heading);
  context.scale(length, growth);
  context.fillStyle = "hsla(" + hue + ",70%," + lightness(63) + ",0.76)";
  context.beginPath();
  context.moveTo(-11, tail * 0.48);
  context.quadraticCurveTo(-19, tail, -26, tail - 7 * tailSize);
  context.lineTo(-23, tail);
  context.lineTo(-26, tail + 7 * tailSize);
  context.quadraticCurveTo(-19, tail, -11, tail * 0.48);
  context.fill();
  context.beginPath();
  context.moveTo(17, 0);
  context.bezierCurveTo(10, -9, -6, -9, -15, tail * 0.37);
  context.bezierCurveTo(-6, 9, 11, 8, 17, 0);
  context.closePath();
  const tint = context.createLinearGradient(0, -8, 0, 8);
  tint.addColorStop(0, "hsl(" + hue + ",73%," + lightness(79) + ")");
  tint.addColorStop(0.52, "hsl(" + hue + ",64%," + lightness(60) + ")");
  tint.addColorStop(1, "hsl(" + hue + ",57%," + lightness(42) + ")");
  context.fillStyle = tint;
  context.fill();
  context.save();
  context.clip();
  context.strokeStyle = "rgba(22,35,46," + (0.05 + traits.pattern * 0.44) + ")";
  context.lineWidth = 1.1 + traits.pattern;
  for (let i = 0; i < Math.ceil(3 * traits.pattern); i++) {
    const x = -4 + 5 * i;
    context.beginPath();
    context.moveTo(x - 2, -10);
    context.lineTo(x + 1, 9);
    context.stroke();
  }
  context.restore();
  context.fillStyle = "#122e36";
  context.beginPath();
  context.arc(11, -1.3, 2, 0, Math.PI * 2);
  context.fill();
  context.fillStyle = night ? "#4c5e6e" : "#effffb";
  context.beginPath();
  context.arc(11.5, -2, 0.72, 0, Math.PI * 2);
  context.fill();
  context.restore();
}

function originalScene() {
  return Boolean(artwork && state);
}

function sceneY(y) {
  return originalScene() ? 27 + y * 0.79 : y;
}

function frameSource(fish, shape, bounds, key, night) {
  const [sx, sy, w, h] = bounds;
  const hueShift = (fish.traits.hue - shape.traits[0]) * 360;
  const saturation = 1 + (fish.traits.pattern - shape.traits[3]) * 1.05;
  if (Math.abs(hueShift) < 0.01 && Math.abs(saturation - 1) < 0.001) {
    return [night ? nightSprites : spriteSheet, sx, sy];
  }
  if (night) key += "/noc";
  let frames = coloredFrames.get(fish.id);
  if (!frames) {
    frames = new Map();
    coloredFrames.set(fish.id, frames);
  }
  if (!frames.has(key)) {
    const colored = document.createElement("canvas");
    colored.width = w;
    colored.height = h;
    const paint = colored.getContext("2d");
    paint.filter = "hue-rotate(" + hueShift + "deg) saturate(" + saturation + ")";
    paint.drawImage(spriteSheet, sx, sy, w, h, 0, 0, w, h);
    paint.filter = "none";
    if (night) dimCanvas(colored);
    frames.set(key, colored);
  }
  return [frames.get(key), 0, 0];
}

function drawOriginalFish(fish, position, phase, shape, bank, night) {
  const right = Math.cos(position.heading) >= 0;
  const side = right ? "prawo" : "lewo";
  const frames = shape[side];
  const n = reducedMotion.matches ? 0 : Math.floor(phase) % frames.length;
  const bounds = frames[n];
  const [, , w, h] = bounds;
  const [source, sx, sy] = frameSource(fish, shape, bounds, side + n, night);
  const growth = 0.54 + 0.46 * Math.min(1, fish.age / 32);
  const animated = !reducedMotion.matches;
  const beat = animated ? Math.sin(phase * Math.PI / 2) : 0;
  const approach = fish.sprite === "matuzale" ? .20 : .34;
  const foreshorten = animated ? 1 - approach * (1 - Math.abs(Math.cos(position.heading))) : 1;
  const xs = growth * foreshorten * (1 + (fish.traits.length - shape.traits[1]) * .68);
  const tailFactor = 1 + (fish.traits.tail - shape.traits[2]) * .77 + .12 * beat;
  const tail = Math.max(1, Math.round(w * 0.29));
  const left = right ? tail : w - tail;
  const lWidth = Math.max(1, Math.round(left * xs * (right ? tailFactor : 1)));
  const rWidth = Math.max(1, Math.round((w - left) * xs * (right ? 1 : tailFactor)));
  const halfWidth = Math.floor((lWidth + rWidth) / 2);
  const x = position.x - halfWidth;
  const spriteHeight = Math.max(1, Math.round(h * growth));
  const bob = Math.round((.75 + Math.min(fish.speed ?? 48, 65) * .014) * beat);
  const topOffset = bob - Math.floor(spriteHeight / 2);
  const pitch = (right ? 1 : -1) * Math.sin(position.heading) * (fish.sprite === "matuzale" ? 13 : 21)
    - 8 * bank - 2 * beat;
  const angle = animated ? Math.round(pitch / 2) * Math.PI / 90 : 0;
  if (lighting) {
    const slope = Math.sin(angle);
    const topExtent = topOffset * Math.cos(angle) + Math.min(-halfWidth * slope, (lWidth + rWidth - halfWidth) * slope);
    position.y = Math.max(position.y, Math.ceil(lighting.fishTop - topExtent));
  }
  const top = position.y + topOffset;
  if (fish.id === selected) {
    context.beginPath();
    context.strokeStyle = "rgba(191,245,229,0.78)";
    context.lineWidth = 1;
    for (const sign of [-1, 1]) {
      const edge = position.x + sign * ((lWidth + rWidth) / 2 + 4);
      context.moveTo(edge - sign * 3, position.y - 4);
      context.lineTo(edge, position.y - 4);
      context.lineTo(edge, position.y + 4);
      context.lineTo(edge - sign * 3, position.y + 4);
    }
    context.stroke();
  }
  context.save();
  if (angle) {
    context.translate(position.x, position.y);
    context.rotate(angle);
    context.translate(-position.x, -position.y);
  }
  context.drawImage(source, sx, sy, left, h, x, top, lWidth, spriteHeight);
  context.drawImage(source, sx + left, sy, w - left, h, x + lWidth, top, rWidth, spriteHeight);
  context.restore();
  return (lWidth + rWidth) / 2;
}

function drawCurrents(seconds, night = false) {
  for (const patch of landscape.patches) {
    const cycle = (seconds / patch.period + patch.phase) % 1;
    const frame = reducedMotion.matches ? 0 : Math.floor(cycle * landscape.frames);
    context.drawImage(night ? nightCurrents : currents, frame * patch.w, patch.row, patch.w, patch.h,
      patch.x, patch.y, patch.w, patch.h);
  }
}

function drawHabitat(seconds, night) {
  if (landscape) {
    context.drawImage(night ? nightLagoon : ambientLagoon ?? lagoon, 0, 0);
    drawCurrents(seconds, night);
  } else context.drawImage(night ? nightSprites : spriteSheet, ...artwork.scene, 0, 0, 480, 320);
  const travel = reducedMotion.matches ? 0 : seconds / 88.5;
  const crawl = travel % 2;
  const side = crawl < 1 ? "prawo" : "lewo";
  const [sx, sy, w, h] = artwork.snail[side][reducedMotion.matches ? 0 : Math.floor(seconds / 0.35) % 2];
  const x = 18 + Math.round(Math.sin(crawl * Math.PI / 2) * 55);
  context.drawImage(night ? nightSprites : spriteSheet, sx, sy, w, h, x, 303 - h, w, h);
  if (!reducedMotion.matches) {
    for (let i = 0; i < 5; i++) {
      const rise = (seconds * (15 + i % 3) + i * 47) % 235;
      const y = Math.round(247 - rise);
      const cx = Math.round(457 - 0.030 * rise + Math.sin(i + rise / 14) * (1.4 + rise / 100));
      const radius = 1 + Number(rise > 68) + Number(i % 3 === 0 && rise > 164);
      context.beginPath();
      context.strokeStyle = night ? "#16333e" : "#41898b";
      context.lineWidth = 1;
      context.arc(cx, y, radius, 0, Math.PI * 2);
      context.stroke();
      context.fillStyle = night ? "#304b52" : "#92c8b9";
      context.fillRect(cx - 1, y - radius, 1, 1);
    }
  }
}

function drawShelter(night) {
  const bounds = [174, 207, 156, 96];
  if (!castleWalls) {
    const wall = document.createElement("canvas");
    wall.width = bounds[2];
    wall.height = bounds[3];
    const paint = wall.getContext("2d");
    paint.drawImage(spriteSheet, ...bounds, 0, 0, wall.width, wall.height);
    const original = paint.getImageData(0, 0, wall.width, wall.height).data;
    paint.drawImage(lagoon, ...bounds, 0, 0, wall.width, wall.height);
    const masonry = paint.getImageData(0, 0, wall.width, wall.height);
    const stone = new Set([0x102c39, 0x214952, 0x081c21]);
    for (let i = 0; i < original.length; i += 4) {
      const color = original[i] * 65536 + original[i + 1] * 256 + original[i + 2];
      if (!stone.has(color)) masonry.data[i + 3] = 0;
    }
    paint.putImageData(masonry, 0, 0);
    castleWalls = [wall, nightCopy(wall)];
  }
  context.drawImage(castleWalls[Number(night)], bounds[0], bounds[1]);
}

function drawSign(sign, board) {
  const { x, y, w, h, digits } = sign;
  context.drawImage(signSheet, 0, board.night ? h : 0, w, h, x, y, w, h);
  if (language === "en" && sign.english) {
    context.fillStyle = board.night ? "#194d43" : "#244144";
    context.fillRect(x+6, y+4, 57, 7);
    context.fillStyle = board.night ? "#acf7cc" : "#bfccb3";
    sign.english.forEach((row, i) => {
      for (let j=0; j<row.length; j++) if (row[j]==="1") context.fillRect(x+10+j, y+5+i, 1, 1);
    });
  }
  for (const [column, number] of [board.population, board.generation].entries()) {
    const text = number > 9999999 ? "9999999+" : String(number);
    const gap = text.length > 4 ? 1 : digits.gap;
    const digitWidth = text.length > 4 ? 3 : digits.w;
    const length = text.length * digitWidth + (text.length - 1) * gap;
    let left = x + digits.center[column] - Math.floor(length / 2);
    for (const digit of text) {
      const index = digit === "+" ? 10 : Number(digit);
      context.drawImage(signSheet, index * digits.w, digits.row + (board.night ? digits.h : 0),
        digits.w, digits.h, left, y + digits.y, digitWidth, digits.h);
      left += digitWidth + gap;
    }
  }
}

function drawAsciiFish(ctx, pose) {
  const side = Math.cos(pose.heading);
  const growth = .54 + .46 * Math.min(1, pose.age / 32);
  const zoom = (pose.scale / .60) * growth;
  const { width: w, height: h } = asciiArt;
  const stroke = Math.sin(pose.phase) * 1.7 * Math.min(1, pose.stroke);
  ctx.save();
  ctx.translate(pose.x, pose.y);
  ctx.rotate((side < 0 ? -1 : 1) * Math.sin(pose.heading) * .419);
  ctx.scale((side < 0 ? 1 : -1) * zoom * (.44 + .56 * Math.abs(side)), zoom);
  ctx.imageSmoothingEnabled = false;
  ctx.drawImage(asciiArt, 0, 0, w - 5, h, -w / 2, -h / 2, w - 5, h);
  ctx.drawImage(asciiArt, w - 5, 0, 5, h, w / 2 - 5, -h / 2 + stroke, 5, h);
  ctx.restore();
}

function drawFishPortrait(art, pose, nori, ascii) {
  const x = portrait.width / 2, y = portrait.height * .53, zoom = 3.85;
  const ratio = zoom / pose.scale;
  portraitContext.clearRect(0, 0, portrait.width, portrait.height);
  for (const [foodX, foodY] of state.food) {
    const px = x + ((nori ? foodX * 480 / width : foodX) - pose.x) * ratio;
    const py = y + ((nori ? sceneY(foodY) * 320 / height : foodY) - pose.y) * ratio;
    if (px < -8 || py < -8 || px > portrait.width + 8 || py > portrait.height + 8) continue;
    LagoonFish.oval(portraitContext, px, py, zoom * 2.2, zoom * 1.87, "#dfa75d");
    LagoonFish.oval(portraitContext, px - zoom * .44, py - zoom * .79, zoom, zoom * .54, "#ffda8b");
  }
  const closeup = { ...pose, x, y, scale: zoom, crumb: pose.crumb && {
    x: x + (pose.crumb.x - pose.x) * ratio, y: y + (pose.crumb.y - pose.y) * ratio,
  } };
  if (ascii) drawAsciiFish(portraitContext, closeup);
  else art.draw(portraitContext, closeup);
}

function drawDetailedFish(motion, position, now, nori) {
  const fish = motion.to;
  const still = reducedMotion.matches;
  const scale = nori ? .60 : .90;
  if (nori) {
    position.x *= 480 / width;
    position.y = sceneY(position.y) * 320 / height;
    const growth = .54 + .46 * Math.min(1, fish.age / 32);
    if (lighting) position.y = Math.max(position.y,
      lighting.fishTop + scale * growth * (motion.art.height + 5 + 6 * motion.art.sail));
  }
  const timeSinceMeal = fish.last_bite && !still ? motionTime(motion, now) - fish.last_bite.at : Infinity;
  const bite = fish.last_bite;
  const crumb = bite && timeSinceMeal >= -.65 && timeSinceMeal < .17 ? {
    x: nori ? bite.x * 480 / width : bite.x, y: nori ? sceneY(bite.y) * 320 / height : bite.y,
  } : null;
  const pose = { ...position, scale, age: fish.age, phase: still ? 0 : finPhase(motion, now),
    bank: still ? 0 : motion.bank, effort: fish.effort, timeSinceMeal, crumb,
    stroke: still ? 0 : motion.cadence * (.72 + .84 * motion.burst + .38 * Math.abs(motion.bank)) };
  const ascii = asciiArt && state.ascii_fish === fish.id;
  if (ascii) drawAsciiFish(context, pose);
  else motion.art.draw(context, pose);
  const radius = scale * motion.art.stretch * (22 + motion.art.tailLength) * (.54 + .46 * Math.min(1, fish.age / 32));
  positions.set(fish.id, { x: pose.x, y: pose.y, radius });
  if (fish.id === selected && !displayOnly) {
    context.strokeStyle = "rgba(191,245,229,.74)";
    context.lineWidth = .8;
    context.beginPath();
    for (const sign of [-1, 1]) {
      const x = pose.x + sign * (radius * (.54 + .46 * Math.abs(Math.cos(pose.heading))) + 3);
      context.moveTo(x - sign * 2.5, pose.y - 3.5);
      context.lineTo(x, pose.y - 3.5);
      context.lineTo(x, pose.y + 3.5);
      context.lineTo(x - sign * 2.5, pose.y + 3.5);
    }
    context.stroke();
    drawFishPortrait(motion.art, pose, nori, ascii);
  }
}

function drawSwimming(motion, now, nori, night) {
  const position = interpolated(motion, now);
  if (motion.art) {
    drawDetailedFish(motion, position, now, nori);
    return;
  }
  if (nori) {
    position.x = Math.round(position.x * 480 / width);
    position.y = Math.round(sceneY(position.y) * 320 / height);
  }
  const shape = nori && artwork.fish[motion.to.sprite];
  const radius = shape ? drawOriginalFish(motion.to, position, finPhase(motion, now), shape, motion.bank, night) : 18;
  if (!shape) drawGenericFish(motion.to, position, now, nori, night);
  positions.set(motion.to.id, { x: position.x, y: position.y, radius });
}

let nextFrame = 0;
function draw(now) {
  requestAnimationFrame(draw);
  if (document.hidden || now < nextFrame) return;
  const interval = 1000 / (reducedMotion.matches ? 10 : 30);
  nextFrame = now + interval - (now - nextFrame) % interval;
  drawFrame(now);
}

function drawFrame(now) {
  const nori = originalScene();
  const sceneWidth = nori ? 480 : width;
  const sceneHeight = nori ? 320 : height;
  portrait.hidden = displayOnly || !motions.get(selected)?.art;
  context.setTransform(tank.width / sceneWidth, 0, 0, tank.height / sceneHeight, 0, 0);
  context.imageSmoothingEnabled = !nori;
  const drift = Math.min(interpolationMs, Math.max(0, now - sampledAt)) / 1000;
  const seconds = (sampledMotion ?? 0) + drift;
  const clock = state?.clock.slice(11, 19).split(":").map(Number) ?? [12, 0, 0];
  const hour = state?.weather?.sky_hour ?? ((clock[0] + clock[1] / 60 + clock[2] / 3600
    + drift * (state?.mode === "demo" ? 24 / 22 : 1 / 3600)) % 24);
  const boardNight = state?.billboard?.night ?? (hour >= 22 || hour < 7);
  const night = nori && boardNight && !lighting;
  if (nori) drawHabitat(seconds, night);
  else context.drawImage(water, 0, 0);
  if (nori && lighting && !reducedMotion.matches) {
    lighting.plankton(context, hour, seconds, state.weather?.surface ?? 0);
  }
  if (state) {
    if (state.habitat) drawHabitatFood(context, state.habitat, reducedMotion.matches ? 0 : seconds);
    const drawBoard = nori && landscape?.sign && state.billboard && signSheet.complete && signSheet.naturalWidth;
    if (drawBoard && (!lighting || !boardNight)) {
      drawSign(landscape.sign, state.billboard);
    }
    context.fillStyle = night ? "#403b2c" : "#d09f62";
    for (const [x, y] of state.food) {
      if (nori) context.fillRect(Math.round(x * 480 / width) - 1, Math.round(sceneY(y) * 320 / height) - 1, 3, 3);
      else {
        context.beginPath();
        context.arc(x, y, 2.3, 0, Math.PI * 2);
        context.fill();
      }
    }
    positions.clear();
    let inCover = false;
    for (const motion of motions.values()) {
      if (motion.to.hiding) {
        drawSwimming(motion, now, nori, night);
        inCover = true;
      }
    }
    if (inCover && nori && landscape) {
      drawShelter(night);
      drawCurrents(seconds, night);
    }
    for (const motion of motions.values()) {
      if (!motion.to.hiding) drawSwimming(motion, now, nori, night);
    }
    if (nori && lighting) {
      lighting.paint(context, hour, reducedMotion.matches ? 0 : seconds, state.weather, reducedMotion.matches);
      if (state.gulls?.length) {
        lighting.gulls(context, state.gulls, sceneWidth / width, reducedMotion.matches ? 0 : drift,
          state.mode === "demo");
      }
      if (drawBoard && boardNight) drawSign(landscape.sign, state.billboard);
    }
  }
}

requestAnimationFrame(draw);

tank.addEventListener("click", event => {
  if (dashboard) return;
  const box = tank.getBoundingClientRect();
  const w = originalScene() ? 480 : width;
  const h = originalScene() ? 320 : height;
  const x = (event.clientX - box.left) * w / box.width;
  const y = (event.clientY - box.top) * h / box.height;
  if (displayOnly) {
    if (x >= 0.375 * w && x <= 0.625 * w && y <= 0.16 * h) feed.click();
    return;
  }
  let nearest = 1;
  let identifier;
  for (const [id, fish] of positions) {
    const distance = Math.hypot((x - fish.x) / (fish.radius + 9), (y - fish.y) / 21);
    if (distance >= nearest) continue;
    nearest = distance;
    identifier = id;
  }
  if (identifier) chooseFish(identifier);
});
fishSelect.addEventListener("change", () => {
  if (fishSelect.value) chooseFish(Number(fishSelect.value));
  else {
    selected = undefined;
    selectedRecord = undefined;
    showFamily(state, null);
    updateNetwork();
    field("#fish-info").replaceChildren(element("p", t("You can also select a fish in the tank.", "Możesz też kliknąć rybę w akwarium."), "muted"));
  }
});

field("#network-detail").addEventListener("toggle", updateNetwork);

weatherMode.addEventListener("change", async () => {
  const errorLabel = field("#weather-error");
  setText(errorLabel, "");
  weatherMode.disabled = true;
  try {
    const result = await request("/api/weather", { mode: weatherMode.value });
    weatherMode.value = result.mode;
  } catch (error) {
    weatherMode.value = state.weather.mode;
    setText(errorLabel, error.message);
  } finally {
    weatherMode.disabled = false;
  }
});

form.addEventListener("submit", async event => {
  event.preventDefault();
  saving = true;
  save.disabled = true;
  const raw = Object.fromEntries(new FormData(form));
  if (!field("#eco-settings").disabled) raw.ecosystem = form.elements.ecosystem.checked;
  const settings = { ...raw, target: Number(raw.target), mutation: Number(raw.mutation), ration: Number(raw.ration) };
  try {
    fillSettings(await request("/api/settings", settings));
    message(t("Settings saved.", "Zapisano ustawienia."));
  } catch (error) {
    message(error.message, true);
  } finally {
    saving = false;
    save.disabled = !state;
  }
});

feed.addEventListener("click", async () => {
  feeding = true;
  feed.disabled = true;
  try {
    const event = await request("/api/feed", {});
    message(t("Added ", "Dodano ") + event.portions + t(" pellets.", " porcji pokarmu."));
  } catch (error) {
    message(error.message, true);
  } finally {
    feeding = false;
    feed.disabled = !state;
  }
});

invite.addEventListener("click", async () => {
  inviting = true;
  invite.disabled = true;
  try {
    await request("/api/visit", {});
    message(t("Matuzale is entering the aquarium.", "Matuzale wpływa do akwarium."));
  } catch (error) {
    message(error.message, true);
  } finally {
    inviting = false;
  }
});

async function poll() {
  try {
    state = await request("/api/state?panel=1" + (selected ? "&fish=" + selected : ""));
    document.body.classList.remove("offline");
    if (detailedTank !== Boolean(state.weather)) {
      detailedTank = Boolean(state.weather);
      tank.classList.toggle("weather-fish", detailedTank);
      resizeTank();
    }
    if (state.billboard) {
      const text = tankDescription + t(" Sign showing living fish ", " Tablica pokazuje liczbę żywych ryb ") + state.billboard.population
        + t(" and highest living generation G", " i najwyższe żywe pokolenie G") + state.billboard.generation + ".";
      if (tank.getAttribute("aria-label") !== text) tank.setAttribute("aria-label", text);
    }
    const visible = state.fish.filter(fish => fish.visible);
    if (state.shark) visible.push(state.shark);
    updateMotions(visible, state.motion ?? performance.now() / 1000);
    if (!displayOnly) updatePanel();
    save.disabled = watching || saving;
    feed.disabled = watching || feeding;
    if (watching) {
      checkpoint.disabled = true;
      setText(field("#mode"), t("Live · View only", "Na żywo · Tylko podgląd"));
    }
  } catch {
    if (watching) document.body.classList.add("offline");
    setText(field("#mode"), t("Waiting for the simulation", "Oczekiwanie na połączenie z symulacją"));
    setText(field("#storage-state"), t("Disconnected from the aquarium", "Brak połączenia z akwarium"));
    checkpoint.disabled = true;
    save.disabled = true;
    feed.disabled = true;
    invite.disabled = true;
  } finally {
    setTimeout(poll, document.hidden ? (watching ? 5000 : 850) : dashboard ? 300 : 165);
  }
}

poll();
