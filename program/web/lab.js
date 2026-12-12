"use strict";

const $ = selector => document.querySelector(selector);
const form = $("#experiment"), controls = form.elements;
const branches = ["a", "b"], colors = ["#80e4cb", "#f4cb88"];
const range = $("#frame"), play = $("#play"), measure = $("#measure");
const background = new Image();
background.src = "/laguna.png";
let result, currentReplay, replayId, polling, playing, saving = false, previewRequest = 0;
const arms = branches.map((name, i) => {
  const panel = $("#branch").content.firstElementChild.cloneNode(true);
  panel.querySelector("h2").textContent = name.toUpperCase();
  panel.querySelector("input").value = i ? .5 : 1.8;
  for (const input of panel.querySelectorAll("input,select")) input.name = name + "_" + input.name;
  $(".lab-tanks").append(panel);
  const surface = panel.querySelector("canvas");
  surface.setAttribute("aria-label", t("Tank ", "Akwarium ") + name.toUpperCase());
  return { ctx: surface.getContext("2d"), summary: panel.querySelector(".arm-summary"), drawings: {} };
});
const errors = {
  "A weather aquarium is required.": "Potrzebne jest akwarium z pogodą.",
  "An experiment is already running.": "Eksperyment już trwa.",
  "Invalid weather.": "Niepoprawna pogoda.",
  "Invalid seed or duration.": "Sprawdź ziarno i czas próby.",
  "Invalid seed range or more than 365 paired days.": "Sprawdź zakres ziaren. Liczba ziaren razy liczba dób nie może przekraczać 365.",
  "Invalid food or ecosystem settings.": "Sprawdź ilość pokarmu i ustawienia ekosystemu.",
  "Invalid starting population.": "Sprawdź populację początkową.",
  "Invalid experiment.": "Sprawdź ustawienia eksperymentu.",
};
function errorMessage(error) {
  $("#lab-error").textContent = (language === "pl" && errors[error.message]) || translated(error.message);
}
async function load(url, body) {
  const response = await fetch(url, body ? {method:"POST", headers:{"Content-Type":"application/json"},
    body: JSON.stringify(body)} : {cache:"no-store"});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error);
  return data;
}

function repaint() {
  if (!currentReplay || !background.naturalWidth) return;
  const index = +range.value;
  for (const [i, key] of branches.entries()) {
    const {ctx, drawings} = arms[i];
    const {frames, traits} = currentReplay[key];
    const frame = frames[Math.min(frames.length - 1, index)];
    ctx.setTransform(2, 0, 0, 2, 0, 0);
    ctx.imageSmoothingEnabled = false;
    ctx.drawImage(background, 0, 0);
    const yOf = y => (27 + y * .79) * 320 / 330;
    if (frame.habitat) drawHabitatFood(ctx, frame.habitat, index * .5);
    ctx.fillStyle = "#ffca7b";
    for (const [x,y] of frame.food) ctx.fillRect(x * 2/3 - 1, yOf(y) - 1, 3, 3);
    for (const [id,x,y,heading,age] of frame.fish) {
      const fish = drawings[id] ??= new LagoonFish(traits[id]);
      fish.draw(ctx, {x:x*2/3, y:yOf(y), heading, age, phase:id+index*.8, scale:.69,
        stroke:.65, bank:0, effort:.35, timeSinceMeal:Infinity});
    }
  }
  $("#elapsed").textContent = currentReplay.day ? t("Day ", "Doba ") + currentReplay.day + " · "
    + (index * 24/44).toLocaleString(locale, {maximumFractionDigits:1}) + " h" : "";
}
background.onload = repaint;
function stopPlayback() {
  clearInterval(playing);
  playing = null;
  play.textContent = t("Play", "Odtwórz");
}
function showReplay(replay) {
  stopPlayback();
  currentReplay = replay;
  arms.forEach(arm => { arm.drawings = {}; });
  range.value = replay.day ? 44 : 0;
  play.hidden = range.hidden = !replay.day;
  repaint();
}
play.addEventListener("click", () => {
  if (playing) return stopPlayback();
  if (+range.value === 44) range.value = 0;
  repaint();
  play.textContent = t("Pause", "Pauza");
  playing = setInterval(() => {
    range.value = +range.value + 1;
    repaint();
    if (+range.value === 44) stopPlayback();
  }, 140);
});
range.addEventListener("input", () => { stopPlayback(); repaint(); });

async function preview() {
  if (result?.history.length || result?.status === "running") return;
  const id = ++previewRequest;
  const source = controls.start.value === "current" ? "current" : controls.seed.value;
  try {
    const frame = await load("/api/experiment/preview?seed=" + encodeURIComponent(source));
    if (id !== previewRequest) return;
    $("#lab-error").textContent = "";
    showReplay({a:frame, b:frame});
    for (const arm of arms) arm.summary.textContent = t("Initial population · ", "Populacja początkowa · ")
      + frame.frames[0].fish.length;
  } catch (error) {
    if (id === previewRequest) errorMessage(error);
  }
}
function settings() {
  const config = {seed:controls.start.value === "current" ? 0 : +controls.seed.value,
    runs:controls.start.value === "current" ? 1 : +controls.runs.value,
    days:+controls.days.value, start:controls.start.value};
  for (const key of branches) config[key] = {weather:controls[key+"_weather"].value,
    ecosystem:controls[key+"_ecosystem"].checked, ration:+controls[key+"_ration"].value};
  return config;
}
function populate(config) {
  controls.runs.value = config.runs || 1;
  for (const key of ["start","seed","days"]) controls[key].value = config[key];
  for (const key of branches) {
    controls[key+"_weather"].value = config[key].weather;
    controls[key+"_ration"].value = config[key].ration;
    controls[key+"_ecosystem"].checked = config[key].ecosystem;
  }
}
function lock(busy) {
  for (const input of form.querySelectorAll("input,select")) input.disabled = busy;
  controls.seed.disabled = busy || controls.start.value === "current";
  controls.runs.disabled = controls.seed.disabled;
  if (controls.start.value === "current") controls.runs.value = 1;
  controls.days.max = Math.floor(365 / +controls.runs.value);
  controls.seed.max = 4294967296 - +controls.runs.value;
  $("#run").hidden = busy;
  $("#stop").hidden = !busy;
}
controls.start.addEventListener("change", () => {lock(false); preview()});
controls.seed.addEventListener("change", preview);
controls.runs.addEventListener("change", () => lock(false));

function trend() {
  const history = result?.history;
  if (!history?.length) return;
  const key = measure.value;
  const factor = ["energy","deep","shoal"].includes(key) ? 100 : 1;
  const value = m => m[key] == null ? null : m[key] * factor;
  const fmt = n => n == null ? "–" : n.toLocaleString(locale, {maximumFractionDigits:1});
  const last = history.at(-1), limits = last.intervals?.[key];
  $("#interval").hidden = $("#sampling").hidden = !last.samples;
  $("#interval").textContent = t("Day ","Doba ") + last.day + " · B − A · 95% · "
    + (limits ? "[" + limits.map(n=>fmt(n*factor)).join(" … ") + "]"
      + (factor===100 ? t(" percentage points"," pkt proc.") : "")
      : t("Incomplete pairs","Niepełne pary"));
  const canvas = $("#trend"), ctx = canvas.getContext("2d");
  const width = canvas.clientWidth, height = 166;
  canvas.width = width * 2; canvas.height = height * 2;
  ctx.scale(2,2);
  const top = factor === 100 ? 100 : Math.max(2, ...history.flatMap(r=>[value(r.a),value(r.b)]));
  const x = i => 42 + (width-66) * (history.length === 1 ? .5 : i/(history.length-1));
  const y = n => 136 - n/top * 122;
  ctx.font = "12px system-ui"; ctx.textAlign = "right";
  for (const n of [0,top/2,top]) {
    ctx.fillStyle="#a4c0c7";ctx.fillText(fmt(n),32,y(n)+4);
    ctx.fillStyle="#27505c";ctx.fillRect(40,y(n),width-56,1);
  }
  ctx.textAlign="center";ctx.fillStyle="#a4c0c7";
  const ticks = new Set([0,Math.floor((history.length-1)/2),history.length-1]);
  for (const i of ticks) ctx.fillText(t("Day ","Doba ")+(i+1),x(i),157);
  branches.forEach((arm,k)=>{
    ctx.strokeStyle = ctx.fillStyle = colors[k];
    if (history.length === 1) {
      const n = value(history[0][arm]);
      if (n == null) return;
      const centre = x(0) + (k ? 1 : -1) * Math.min(80, (width-66)/4);
      const size = Math.min(94, (width-66)/3);
      ctx.fillRect(centre-size/2, y(n), size, 136-y(n));
      ctx.fillText(arm.toUpperCase()+" · "+fmt(n), centre, y(n)-4);
      return;
    }
    ctx.setLineDash(k ? [5,4] : []); ctx.lineWidth=2;
    ctx.beginPath();
    let gap=true;
    history.forEach((row,i)=>{
      const n = value(row[arm]);
      if (n == null) { gap=true; return; }
      if (gap) ctx.moveTo(x(i), y(n)); else ctx.lineTo(x(i), y(n));
      gap=false;
      if (history.length<50) ctx.fillRect(x(i)-2,y(n)-2,4,4);
    });
    ctx.stroke();
  });
  const rows = history.slice(-5).map(r=>{
    const row=document.createElement("tr"),a=value(r.a),b=value(r.b);
    for (const n of [r.day,a,b,a==null || b==null ? null : b-a]) row.insertCell().textContent=fmt(n);
    return row;
  });
  $("#daily tbody").replaceChildren(...rows);
  canvas.setAttribute("aria-label", measure.selectedOptions[0].textContent + " · " + rows.at(-1).innerText);
}
measure.onchange = trend;
new ResizeObserver(trend).observe($("#trend"));

function results(data) {
  const status = {running:t("Running", "W toku"), stopped:t("Stopped", "Zatrzymano"),
    complete:t("Complete","Zakończono"), failed:t("Experiment failed","Błąd eksperymentu"),
    idle:t("Ready to compare","Gotowe do porównania")};
  const config = data.config;
  if (config && result?.version !== data.version) populate(config);
  result = data;
  lock(data.status === "running");
  $("#lab-status").textContent = status[data.status] + (config ? " · " + data.history.length + "/" + config.days : "");
  const last = data.history.at(-1);
  $(".lab-results").hidden = $("#download").hidden = !last;
  if (!last) {
    play.hidden = range.hidden = true;
    if (data.status !== "idle") {
      stopPlayback();
      currentReplay = null;
      $("#elapsed").textContent = "";
      arms.forEach(arm => {
        arm.ctx.clearRect(0,0,480,320);
        arm.summary.textContent = t("Waiting for the first day", "Oczekiwanie na pierwszą dobę");
      });
    }
    return;
  }
  const description = [last.samples ? t("Seeds ","Ziarna ")+config.seed+"–"+(config.seed+config.runs-1)
    : t("Seed ","Ziarno ")+config.seed];
  for (const [i,key] of branches.entries()) {
    const m=(last.samples?.[0] || last)[key], arm=config[key];
    const weather=controls[key+"_weather"].querySelector('[value="'+arm.weather+'"]').textContent;
    description.push(key.toUpperCase()+" · "+weather+" · "+arm.ration.toLocaleString(locale)
      + (arm.ecosystem ? t(" + living lagoon"," + żywa laguna") : ""));
    arms[i].summary.textContent = (last.samples ? t("Seed ","Ziarno ")+config.seed+" · " : "")
      + t("Day ","Doba ")+last.day+" · "+m.population+t(" fish"," ryb")
      +" · G"+m.generation+t(" · meals "," · posiłki ")+m.meals+t(" · pellets "," · okruchy ")+m.pellets;
  }
  $("#conditions").textContent=description.join("   /   ");
  trend();
}

async function refresh(first) {
  clearTimeout(polling);
  if (saving) return;
  try {
    let data = await load("/api/experiment");
    if (saving) return;
    const token = d => d.version + "-" + d.history.length;
    if (data.history.length && replayId !== token(data) && !playing) {
      data = await load("/api/experiment?replay=1");
      if (saving) return;
      if (data.replay) {
        replayId = token(data);
        showReplay(data.replay);
      }
    }
    results(data);
    if (first && !data.config) await preview();
    if (data.status === "running" || (data.history.length && replayId !== token(data))) {
      polling = setTimeout(()=>refresh(false),1100);
    }
  } catch (error) {
    errorMessage(error);
    polling = setTimeout(()=>refresh(false),3000);
  }
}
async function change(stop) {
  if (saving) return;
  saving=true; ++previewRequest;
  $("#stop").disabled = $("#run").disabled = true;
  try {
    const data=await load("/api/experiment"+(stop ? "/stop" : ""),stop ? {} : settings());
    $("#lab-error").textContent="";
    results(data);
  } catch(error) { errorMessage(error); }
  finally {
    saving=false;
    $("#stop").disabled = $("#run").disabled = false;
    refresh(false);
  }
}
form.onsubmit = event => {event.preventDefault(); change(false)};
$("#stop").onclick = () => change(true);
$("#download").onclick = () => {
  const {config,history}=result;
  const columns = Object.keys(history[0].a);
  const lines = [["seed","start","day","tank","weather","ration","ecosystem",...columns]];
  for (const row of history) for (const [i, pair] of (row.samples || [row]).entries()) {
    for (const key of branches) {
      const arm=config[key];
      lines.push([config.seed+i,config.start,row.day,key.toUpperCase(),arm.weather,arm.ration,arm.ecosystem,...columns.map(k=>pair[key][k])]);
    }
  }
  const link=document.createElement("a");
  link.href = URL.createObjectURL(new Blob([lines.map(line=>line.join(",")).join("\r\n")],{type:"text/csv"}));
  link.download="nori-lab-"+config.seed+".csv"; link.click();
  setTimeout(()=>URL.revokeObjectURL(link.href),1000);
};
refresh(true);
