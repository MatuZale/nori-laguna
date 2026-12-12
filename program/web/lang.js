"use strict";

const language = (() => {
  const explicit = new URLSearchParams(location.search).get("lang");
  let saved;
  try { saved = localStorage.getItem("nori-language"); } catch { /* Private browsing. */ }
  const lang = (explicit || saved) === "pl" ? "pl" : "en";
  document.documentElement.lang = lang;
  if (lang === "pl") {
    const labels = [...document.querySelectorAll("[data-pl]")];
    for (const template of document.querySelectorAll("template")) {
      labels.push(...template.content.querySelectorAll("[data-pl]"));
    }
    for (const node of labels) {
      const text = node.firstChild;
      text.nodeValue = text.nodeValue.replace(text.nodeValue.trim(), node.dataset.pl);
    }
    for (const node of document.querySelectorAll("[data-aria-pl]")) {
      node.setAttribute("aria-label", node.dataset.ariaPl);
    }
  }
  for (const button of document.querySelectorAll("[data-lang]")) {
    const next = button.dataset.lang;
    button.setAttribute("aria-pressed", String(next === lang));
    button.addEventListener("click", () => {
      if (next === lang) return;
      try { localStorage.setItem("nori-language", next); } catch { /* Use the URL alone. */ }
      const url = new URL(location.href);
      url.searchParams.set("lang", next);
      const fish = document.querySelector("#fish-select")?.value;
      if (fish) url.searchParams.set("fish", fish);
      else url.searchParams.delete("fish");
      location.replace(url);
    });
  }
  for (const link of document.querySelectorAll("a[href]:not([target])")) {
    if (link.getAttribute("href").startsWith("#")) continue;
    const url = new URL(link.href);
    if (url.origin !== location.origin) continue;
    url.searchParams.set("lang", lang);
    link.href = url.href;
  }
  return lang;
})();
const locale = language === "pl" ? "pl-PL" : "en-GB";
const t = (en, pl) => language === "pl" ? pl : en;

// Older clients and saves use Polish names for model actions and error messages.
const modelText = {
  "Eksploruje": "Exploring", "Szuka pokarmu": "Looking for food", "Trzyma się ławicy": "Shoaling",
  "Ucieka": "Fleeing", "Schodzi głębiej": "Diving", "Płynie do zamku": "Heading to the castle",
  "Dryfuje": "Drifting", "Pływa zrywami": "Darting", "Obserwuje": "Watching",
  "Chowa się w zamku": "Taking shelter in the castle", "Wraca do kadru": "Returning to view",
  "Odpoczywa poza kadrem": "Resting out of view", "Wypływa poza kadr": "Swimming out of view",
  "Kryje się": "Hiding", "Wraca na żerowisko": "Returning to a feeding spot",
  "Obserwuje Matuzale": "Watching Matuzale", "Obserwuje mewę": "Watching a gull",
  "Bada światło": "Inspecting the light", "Osiada przy wieżyczce": "Settling on the tower",
  "Odpoczywa przy zamku": "Resting by the castle", "Dryfuje z prądem": "Drifting with the current",
  "Płoszy się i zrywa": "Startled and darting", "Obserwuje bąbelki": "Watching bubbles",
  "Oczekiwano ustawień akwarium.": "Aquarium settings required.",
  "Cel populacji musi wynosić od 8 do 32.": "Choose a population between 8 and 32.",
  "Szansa mutacji musi wynosić od 0 do 50%.": "Mutation probability must be between 0 and 50%.",
  "Podaj godzinę w formacie GG:MM.": "Enter a time in HH:MM format.",
  "Podaj poprawną godzinę karmienia.": "Enter a valid feeding time.",
  "Porcja na rybę musi wynosić od 0,5 do 3.": "Choose between 0.5 and 3 pellets per fish.",
  "Wybierz sposób i miejsce podawania pokarmu.": "Choose a food distribution.",
  "Niepoprawne ustawienia ekosystemu.": "Invalid ecosystem settings.",
  "Ekosystem wymaga trybu pogody.": "The ecosystem requires weather mode.",
  "Ręczna wizyta jest dostępna w trybie testowym.": "Invitations are available in demo mode.",
  "Matuzale jest już w akwarium lub czeka na wolne miejsce.": "Matuzale is already here or waiting for space.",
  "Wybierz dostępny tryb pogody.": "Choose an available weather mode.",
  "Podaj numer ryby.": "Enter a fish ID.", "Nie znaleziono tej ryby.": "Fish not found.",
  "Baza danych jest chwilowo niedostępna.": "Database temporarily unavailable.",
  "Zapis nie powiódł się. Spróbuj ponownie.": "Save failed. Try again.",
  "Otwórz panel na adresie serwera akwarium.": "Open the panel at the aquarium server address.",
  "Potrzebne są dane JSON.": "JSON required.", "Niepoprawne dane JSON.": "Invalid JSON."
};
const translated = text => language === "pl" ? text : modelText[text] ?? text;
