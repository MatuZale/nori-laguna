"use strict";

const familyPanel = document.querySelector("#family");
const tabs = familyPanel.querySelectorAll("[data-tab]");
const habits = {
  observing: t("Observing", "Trwa obserwacja"), shelter: t("Shelter seeker", "Szuka schronienia"),
  social: t("Shoal swimmer", "Trzyma się grupy"), explorer: t("Explorer", "Odkrywca"),
  solitary: t("Solitary swimmer", "Samotnik"), mixed: t("Mixed behaviour", "Zmienny styl"),
};
let familyTab = "day";
let familyKey = "";
let lastProfile = "";

function ratio(value) {
  return value == null ? "–" : value.toLocaleString(locale, { style: "percent", maximumFractionDigits: 1 });
}

function observed(row) {
  return row.hours.toLocaleString(locale, { maximumFractionDigits: 1 }) + t(" h · ", " godz. · ")
    + row.samples.toLocaleString(locale) + t(" samples", " pomiarów");
}

function lifetime(row) {
  const panel = field("#profile");
  panel.hidden = !row;
  if (!row) return;
  setText(field("#habit"), habits[row.habit]);
  setText(field("#life-stats"), observed(row) + t(" · alongside others ", " · obok innych ") + ratio(row.together)
    + t(" · explored ", " · odwiedzone pola ") + row.visited + "/72");
  setText(field("#diet"), t("Meals since tracking began", "Posiłki od początku obserwacji")
    + t(" · pellets ", " · okruchy ") + (row.meals - row.plankton - row.plants)
    + t(" · plankton ", " · plankton ") + row.plankton + t(" · plants ", " · rośliny ") + row.plants);
  setText(field("#zones"), row.zones ? t("Visible time · top / middle / bottom ", "Czas w kadrze · góra / środek / dno ")
    + row.zones.map(ratio).join(" / ") : "");
  setText(field("#fronts"), row.fronts ? t("Descents after rough water began ", "Zejścia głębiej po wzburzeniu wody ")
    + row.descents + "/" + row.fronts + t(" · at least 10% of tank depth after 3 s", " · o min. 10% głębokości po 3 s")
    : t("Waiting for a change from calm to rough water.", "Oczekiwanie na przejście od spokojnej do wzburzonej wody."));
}

function relativeHeader(person, index) {
  const th = element("th");
  th.scope = "col";
  if (person.traits) {
    const canvas = element("canvas");
    canvas.width = 224;
    canvas.height = 124;
    canvas.setAttribute("aria-hidden", "true");
    new LagoonFish(person.traits).draw(canvas.getContext("2d"),
      { x: 130, y: 70, heading: 0, age: 40, phase: .3, scale: 2.45, stroke: .54, bank: 0,
        effort: .35, timeSinceMeal: Infinity });
    th.append(canvas);
  }
  th.append(element("small", index ? t("Parent", "Rodzic") : t("Selected", "Wybrana")));
  const name = element(index && person.traits ? "button" : "strong", person.name || "#" + person.id);
  if (name.tagName === "BUTTON") {
    name.type = "button";
    name.addEventListener("click", () => chooseFish(person.id));
  }
  th.append(name);
  if (person.generation != null) th.append(element("small", "G" + person.generation));
  return th;
}

function tableRow(title, values, classes = []) {
  const tr = element("tr"), th = element("th", title);
  th.scope = "row";
  tr.append(th, ...values.map((v, i) => element("td", v, classes[i])));
  return tr;
}

function inheritance(people, record) {
  return Object.entries(names).map(([key, title]) => {
    const values = people.map(person => person.traits?.[key]);
    const mutation = record.mutations[key];
    const classes = values.map((value, i) => {
      if (mutation) return i === 0 ? "mutated" : "";
      return people.length > 1 && value != null && value === values[0] ? "shared" : "";
    });
    return tableRow(title, values.map(v => v == null ? "–" : key === "hue" ? degree(v) : ratio(v)), classes);
  });
}

function dayRows(rows, people) {
  const result = [tableRow(t("Inherited sociability", "Stadność w genach"),
    people.map(p => ratio(p.traits?.schooling)))];
  function add(name, value) {
    result.push(tableRow(name, rows.map((row, i) => row ? value(row, i) : "–")));
  }
  add(t("Hours observed", "Godziny obserwacji"), r => r.hours.toLocaleString(locale, {maximumFractionDigits: 2}));
  add(t("Shoaling action", "Wybór ławicy"), r => ratio(r.shoal));
  add(t("Alongside another fish", "Obok innej ryby"), r => ratio(r.together));
  add(t("Alongside the young", "Razem z młodą"), (r, i) => i ? ratio(r.with_young) : "–");
  add(t("Areas visited", "Odwiedzone pola"), r => r.visited + " / 72");
  add(t("Meals", "Posiłki"), r => r.meals);
  add(t("Deep in rough water", "W głębi podczas fal"), r => ratio(r.deep));
  add(t("Descents / fronts", "Zejścia / fronty"), r => r.fronts ? r.descents + " / " + r.fronts : "–");
  return result;
}

function showFamily(snapshot, record) {
  familyPanel.hidden = !record || !snapshot?.weather || dashboard || displayOnly;
  if (familyPanel.hidden) {
    familyKey = lastProfile = "";
    lifetime(null);
    return;
  }
  const obs = record.death?.observations || (snapshot.observations?.id === record.id ? snapshot.observations : null);
  lifetime(obs?.life);
  const relatives = record.family || [];
  const people = [record, ...relatives];
  const day = obs?.day;
  const key = record.id + "/" + familyTab;
  field("#latest").disabled = !snapshot.recent.length;
  if (key !== familyKey) {
    familyKey = key;
    lastProfile = "";
    setText(field("#family-title"), t("Family", "Rodzina") + " · " + fishName(record));
    const header = element("tr");
    header.append(element("th", t("Comparison", "Porównanie")), ...people.map(relativeHeader));
    field("#comparison thead").replaceChildren(header);
    tabs.forEach(button => button.setAttribute("aria-pressed", String(button.dataset.tab === familyTab)));
  }
  const signature = familyTab === "traits" ? "traits" : JSON.stringify(day ?? null);
  if (signature === lastProfile) return;
  lastProfile = signature;
  const genes = familyTab === "traits";
  const present = !!day?.[0] && day.length === people.length;
  field("#comparison").hidden = !genes && !present;
  setText(field("#duration"), genes ? t("At birth", "Przy narodzinach") : present ? observed(day[0]) : "");
  const body = field("#comparison tbody");
  let note;
  if (genes) {
    body.replaceChildren(...inheritance(people, record));
    note = t("Mint marks identical values. Gold marks mutations. Portraits use the same age.",
      "Miętowy oznacza identyczne wartości, złoty mutacje. Portrety pokazują ten sam wiek.");
  } else if (present) {
    body.replaceChildren(...dayRows(day, people));
    note = t("First 24 hours together. Alongside means up to 52 units apart with headings within 45°. Each column uses its own observation time. A dash means no data.",
      "Pierwsze 24 godziny. Wspólne pływanie oznacza odległość do 52 jednostek i różnicę kierunków do 45°. Każda kolumna używa własnego czasu obserwacji. Kreska oznacza brak danych.");
  } else {
    note = !relatives.length ? t("Founder. Choose a descendant to see the first day with its parents.",
      "Ryba założycielska. Wybierz potomka, aby zobaczyć jego pierwszą dobę z rodzicami.")
      : t("No first-day observations for this fish. Inherited traits are still available.",
        "Brak obserwacji pierwszej doby tej ryby. Możesz porównać odziedziczone cechy.");
  }
  setText(field("#family-note"), note);
}

tabs.forEach(button => button.addEventListener("click", () => {
  familyTab = button.dataset.tab;
  showFamily(state, selectedRecord);
}));
familyPanel.querySelector("#latest").addEventListener("click", () => {
  if (state.recent.length) chooseFish(state.recent[0].id);
});
