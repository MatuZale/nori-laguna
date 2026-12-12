#!/usr/bin/env python3
"""Run the aquarium on a Raspberry Pi or on a development machine."""

import argparse
import csv
import fcntl
import io
import json
import os
import signal
import sqlite3
import sys
import threading
import time
from contextlib import ExitStack
from copy import deepcopy
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlsplit
from http.client import HTTPException

import stacja
import laboratory
import profiles
from body import BODY_TRAITS, complete_traits
from ecosystem import DEATH_CAUSES
from model import Aquarium, DEMO_DAY_SECONDS, TRAITS, WARSAW
from network import BASE_LINKS, from_offsets

ROOT = Path(__file__).resolve().parent
DEMO_START = datetime(2026, 1, 2, 17, tzinfo=WARSAW).timestamp()
STEP = 0.10
LIVE_CHECKPOINT = 3600
WEATHER_CHECKPOINT = 300
DEMO_CHECKPOINT = 4
CHECKPOINT_RETRY = 4
STATIC = {
    "/lab": ("lab.html", "text/html; charset=utf-8"),
    "/lab.js": ("lab.js", "text/javascript; charset=utf-8"),
    "/lang.js": ("lang.js", "text/javascript; charset=utf-8"),
    "/family.js": ("family.js", "text/javascript; charset=utf-8"),
    "/habitat.js": ("habitat.js", "text/javascript; charset=utf-8"),
    "/": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/ryby.js": ("ryby.js", "text/javascript; charset=utf-8"),
    "/swiatlo.js": ("swiatlo.js", "text/javascript; charset=utf-8"),
    "/style.css": ("style.css", "text/css; charset=utf-8"),
    "/nori.json": ("nori.json", "application/json; charset=utf-8"),
    "/nori.png": ("nori.png", "image/png"),
    "/laguna.png": ("laguna.png", "image/png"),
    "/laguna-promienie.png": ("laguna-promienie.png", "image/png"),
    "/laguna-ruch.png": ("laguna-ruch.png", "image/png"),
    "/laguna-tablica.png": ("laguna-tablica.png", "image/png"),
    "/laguna.json": ("laguna.json", "application/json; charset=utf-8"),
}


def label(en, pl):
    return pl if os.environ.get("NORI_LANG") == "pl" else en


def encode(payload):
    return json.dumps(payload, ensure_ascii=False, separators=(",", ":"))


class Store:
    def __init__(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.lock = path.with_suffix(path.suffix + ".lock").open("a")
        try:
            fcntl.flock(self.lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            self.lock.close()
            raise ValueError(label("Another aquarium is using this save.", "Ten plik danych jest już używany przez inne akwarium.")) from None
        try:
            self.db = sqlite3.connect(path, check_same_thread=False)
            self.db.execute("PRAGMA journal_mode = WAL")
            self.db.execute("PRAGMA synchronous = FULL")
            if sys.platform == "darwin":
                self.db.execute("PRAGMA fullfsync = ON")
            self.db.execute("PRAGMA wal_autocheckpoint = 128")
            self.db.execute("PRAGMA journal_size_limit = 1048576")
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS snapshot (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS checkpoint (id INTEGER PRIMARY KEY, saved_at REAL NOT NULL, reason TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS births (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS deaths (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS visits (id INTEGER PRIMARY KEY, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS feedings (
                    id INTEGER PRIMARY KEY, day TEXT NOT NULL, automatic INTEGER NOT NULL, body TEXT NOT NULL
                );
                CREATE UNIQUE INDEX IF NOT EXISTS automatic_feeding_per_day ON feedings(day) WHERE automatic = 1;
            """)
            row = self.db.execute("SELECT saved_at, reason FROM checkpoint WHERE id=1").fetchone()
            self.last_save = {"at": row[0], "reason": row[1]} if row else None
            self.restored_at = self.last_save["at"] if self.last_save else None
        except Exception:
            if hasattr(self, "db"):
                self.db.close()
            self.lock.close()
            raise

    def load(self):
        row = self.db.execute("SELECT body FROM snapshot WHERE id = 1").fetchone()
        return json.loads(row[0]) if row else None

    def save(self, aquarium, reason="auto"):
        saved_at = time.time()
        with self.db:
            for kind, record in aquarium.events:
                if kind == "birth":
                    self.db.execute("INSERT INTO births VALUES (?, ?)", (record["id"], encode(record)))
                elif kind == "death":
                    self.db.execute("INSERT INTO deaths VALUES (?, ?)", (record["id"], encode(record)))
                elif kind == "visit":
                    self.db.execute("INSERT INTO visits VALUES (?, ?)", (record["id"], encode(record)))
                elif kind == "feed":
                    self.db.execute("INSERT INTO feedings VALUES (?, ?, ?, ?)", (
                        record["id"], record["day"], record["automatic"], encode(record),
                    ))
                else:
                    raise ValueError("Nieznane zdarzenie akwarium.")
            self.db.execute("INSERT INTO snapshot VALUES (1, ?) ON CONFLICT(id) DO UPDATE SET body=excluded.body",
                            (encode(aquarium.data),))
            self.db.execute("INSERT INTO checkpoint VALUES (1, ?, ?) ON CONFLICT(id) DO UPDATE "
                            "SET saved_at=excluded.saved_at, reason=excluded.reason", (saved_at, reason))
        self.last_save = {"at": saved_at, "reason": reason}
        aquarium.events.clear()

    def birth(self, identifier):
        row = self.db.execute(
            "SELECT births.body, deaths.body FROM births LEFT JOIN deaths USING (id) WHERE births.id = ?",
            (identifier,),
        ).fetchone()
        if not row:
            return None
        record = json.loads(row[0])
        if row[1]:
            record["death"] = json.loads(row[1])
        return record

    def csv(self, *, body_traits=False, english=False):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=";")
        writer.writerow([
            "fish", "parent_a", "parent_b", "generation", "source", "aquarium_time",
            "hue", "length", "tail", "pattern", "curiosity", "schooling", "weight_offsets", "mutations",
            "name", "sprite", "neurons", "connections_and_weights", "inherited_learning",
            "boldness", "death", "cause", "meals", "energy_spent", *(BODY_TRAITS if body_traits else []),
        ] if english else [
            "ryba", "rodzic_a", "rodzic_b", "pokolenie", "pochodzenie", "czas_akwarium",
            "odcień", "długość", "ogon", "wzór", "ciekawość", "stadność", "odchylenia_wag_sieci", "mutacje",
            "imię", "sylwetka", "neurony", "połączenia_i_wagi", "wagi_przejęte_po_uczeniu",
            "śmiałość", "śmierć", "przyczyna", "posiłki", "zużyta_energia",
            *(["wysokość_ciała", "wysokość_płetwy_grzbietowej"] if body_traits else []),
        ])
        rows = self.db.execute("SELECT births.body, deaths.body FROM births LEFT JOIN deaths USING (id) ORDER BY id")
        for body, death_body in rows:
            item = json.loads(body)
            death = json.loads(death_body) if death_body else {}
            parents = [*item["parents"], "", ""][:2]
            network = item.get("network") or from_offsets(item["weights"])
            values = {(a, b): weight for a, b, weight in network["links"]}
            offsets = [values[(a, b)] - base if (a, b) in values else None for a, b, base in BASE_LINKS]
            measurements = []
            if body_traits:
                traits = complete_traits(item["traits"])
                measurements = [round(traits[key], 4) for key in BODY_TRAITS]
            writer.writerow([
                item["id"], *parents, item["generation"],
                item["source"] if english else {"founder": "założyciel", "pair": "para", "bank": "rezerwa"}[item["source"]],
                item["at"], *[round(item["traits"][key], 4) for key in TRAITS[:-1]],
                encode(offsets), encode(item["mutations"]), item.get("name"), item.get("sprite"),
                encode(network["nodes"]), encode(network["links"]), encode(item.get("inherited_learning", [])),
                item["traits"].get("boldness"), death.get("at"),
                death.get("cause") if english else
                "wyczerpanie we wzburzonej wodzie" if death.get("cause") == "exhaustion" and "weather_work" in death
                else DEATH_CAUSES.get(death.get("cause")),
                death.get("meals"), death.get("spent"), *measurements,
            ])
        return stream.getvalue().encode("utf-8-sig")

    def visits_csv(self, english=False):
        stream = io.StringIO(newline="")
        writer = csv.writer(stream, delimiter=";")
        writer.writerow(["visit", "aquarium_time", "duration_s", "seen", "fled", "hid", "ate_nearby", "responses"]
                        if english else ["wizyta", "czas_akwarium", "czas_trwania_s", "zauważyły", "uciekały",
                         "kryły_się", "jadły_w_pobliżu", "reakcje"])
        for body, in self.db.execute("SELECT body FROM visits ORDER BY id"):
            item = json.loads(body)
            writer.writerow([item[key] for key in ("id", "at", "elapsed", "seen", "fled", "hid", "ate")]
                            + [encode(item["responses"])])
        return stream.getvalue().encode("utf-8-sig")

    def close(self):
        self.db.close()
        self.lock.close()


class Simulation:
    def __init__(self, aquarium, store):
        self.aquarium, self.store = aquarium, store
        self.lock = threading.Lock()
        self.stop = threading.Event()
        self.problem = False
        self.last_attempt = time.monotonic()
        self.interval = (DEMO_CHECKPOINT if aquarium.mode == "demo" else
                         WEATHER_CHECKPOINT if aquarium.weather_demo else LIVE_CHECKPOINT)
        self.thread = threading.Thread(target=self._loop, name="akwarium", daemon=True)
        self.station_wake = threading.Event()
        self.station_error = False
        self.lab = laboratory.Laboratory()
        self.station_thread = threading.Thread(target=self._station_loop, name="stacja-EPGD", daemon=True)

    def start(self):
        self.thread.start()
        if self.aquarium.weather_demo:
            self.station_thread.start()

    def _station_loop(self):
        due = 0.0
        while not self.stop.is_set():
            self.station_wake.clear()
            with self.lock:
                active = self.aquarium.data["weather"]["mode"] == "station"
            if active and time.monotonic() >= due:
                try:
                    report = stacja.fetch()
                    if not stacja.fresh(report, time.time()):
                        raise ValueError("Brak świeżego pomiaru.")
                    with self.lock:
                        weather = self.aquarium.data["weather"]
                        if report["at"] >= weather.get("observation", {}).get("at", 0):
                            weather["observation"] = report
                        self.station_error = False
                    interval = stacja.REFRESH
                except (OSError, ValueError, HTTPException):
                    with self.lock:
                        self.station_error = True
                    interval = stacja.RETRY
                due = time.monotonic() + interval
            if not self.stop.is_set():
                self.station_wake.wait(max(.1, due - time.monotonic()) if active else None)

    def _loop(self):
        previous = time.monotonic()
        while not self.stop.wait(STEP):
            now = time.monotonic()
            seconds = min(0.45, now - previous)
            previous = now
            with self.lock:
                self.aquarium.advance(seconds, time.time())
                life_event = self.aquarium.mode == "live" and self.aquarium.weather_demo and bool(self.aquarium.events)
                due = now - self.last_attempt >= (CHECKPOINT_RETRY if self.problem else self.interval)
                if due or (life_event and not self.problem):
                    try:
                        self._save("event" if life_event else "auto")
                    except sqlite3.Error:
                        pass  # The failed transaction is retried with all pending events.

    def _save(self, reason):
        self.last_attempt = time.monotonic()
        try:
            self.store.save(self.aquarium, reason)
        except sqlite3.Error as error:
            if not self.problem:
                print(label("Save failed · ", "Błąd zapisu danych akwarium · ") + str(error), file=sys.stderr, flush=True)
            self.problem = True
            raise
        self.problem = False

    def _storage(self):
        remaining = max(0, self.last_attempt + (CHECKPOINT_RETRY if self.problem else self.interval) - time.monotonic())
        return {"ok": not self.problem, "last": self.store.last_save, "interval": self.interval,
                "next_at": time.time() + remaining, "restored_at": self.store.restored_at}

    def view(self, selected=None, *, panel=False):
        with self.lock:
            view = self.aquarium.view()
            if view.get("weather", {}).get("station"):
                view["weather"]["station"]["retrying"] = self.station_error
            if len(view["cohorts"]) > 11:
                view["cohorts"] = [view["cohorts"][0], *view["cohorts"][-10:]]
            view["storage_ok"] = not self.problem
            view["storage"] = self._storage()
            if selected is not None:
                view["network"] = self.aquarium.network_view(selected)
                if self.aquarium.weather_demo:
                    resident = next((f for f in self.aquarium.fish if f["id"] == selected), None)
                    if resident:
                        view["observations"] = {"id": selected, **profiles.view(resident)}
            if panel:
                view["recent"] = [{key: item[key] for key in ("id", "generation", "source", "mutations")}
                                  for item in view["recent"]]
                last_visit = view["visitor"]["last"]
                if last_visit:
                    view["visitor"]["last"] = {key: value for key, value in last_visit.items() if key != "responses"}
            return view

    def birth(self, identifier):
        with self.lock:
            record = self._record(identifier)
            if record and self.aquarium.weather_demo:
                record["family"] = []
                for key in record["parents"]:
                    parent = self._record(key)
                    record["family"].append({k: parent.get(k) for k in ("id", "name", "generation", "traits")}
                                            if parent else {"id": key})
            return record

    def _record(self, identifier):
        record = self.store.birth(identifier)
        for kind, event in self.aquarium.events:
            if event["id"] == identifier:
                if kind == "birth":
                    record = dict(event)
                elif kind == "death" and record is not None:
                    record["death"] = event
        if record and self.aquarium.weather_demo:
            record = {**record, "traits": complete_traits(dict(record["traits"]))}
        return record

    def screen(self):
        with self.lock:
            return self.aquarium.screen()

    def csv(self, english=False):
        with self.lock:
            self._save("export")
            return self.store.csv(body_traits=self.aquarium.weather_demo, english=english)

    def visits_csv(self, english=False):
        with self.lock:
            self._save("export")
            return self.store.visits_csv(english)

    def change(self, operation, values):
        with self.lock:
            if operation == "experiment":
                laboratory.validate(values)
                snapshot = None
                if values["start"] == "current" and self.aquarium.weather_demo:
                    snapshot = deepcopy(self.aquarium.data)
                    values["seed"] = snapshot["weather"]["seed"]
                self.lab.start(values, snapshot)
                return self.lab.view()
            if operation == "cancel":
                self.lab.stop()
                return self.lab.view()
            if operation == "save":
                self._save("manual")
                return self._storage()
            old_state = deepcopy(self.aquarium.data)
            old_events = list(self.aquarium.events)
            try:
                if operation == "settings":
                    self.aquarium.configure(values)
                    result = dict(self.aquarium.settings)
                elif operation == "feed":
                    result = self.aquarium.feed(automatic=False)
                elif operation == "weather":
                    result = self.aquarium.set_weather(values.get("mode") if isinstance(values, dict) else None)
                else:
                    result = self.aquarium.request_visit()
                self._save(operation)
                if operation == "weather":
                    self.station_wake.set()
                return result
            except (ValueError, sqlite3.Error):
                self.aquarium.data = old_state
                self.aquarium.events = old_events
                raise

    def close(self):
        self.stop.set()
        self.lab.close()
        self.station_wake.set()
        if self.thread.is_alive():
            self.thread.join()
        if self.station_thread.is_alive():
            self.station_thread.join()
        self._save("shutdown")


def get_route(simulation, target):
    parsed = urlsplit(target)
    if parsed.path == "/api/experiment/preview":
        raw = parse_qs(parsed.query).get("seed", [""])[0]
        if raw == "current":
            with simulation.lock:
                tank = simulation.aquarium
                if not tank.weather_demo:
                    return json_response(400, {"error": "A weather aquarium is required."})
                return json_response(200, laboratory.preview(tank))
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 10 or int(raw) > 4294967295:
            return json_response(400, {"error": "Invalid seed or duration."})
        return json_response(200, laboratory.preview(Aquarium("demo", int(raw), laboratory.START, weather_demo=True)))
    if parsed.path == "/api/experiment":
        return json_response(200, simulation.lab.view(parse_qs(parsed.query).get("replay") == ["1"]))
    if parsed.path in STATIC or parsed.path == "/hdmi":
        filename, content_type = STATIC["/" if parsed.path == "/hdmi" else parsed.path]
        return 200, content_type, (ROOT / "web" / filename).read_bytes(), {}
    if parsed.path == "/api/state":
        query = parse_qs(parsed.query)
        raw = query.get("fish", [""])[0]
        selected = int(raw) if raw.isascii() and raw.isdecimal() and len(raw) <= 12 else None
        return json_response(200, simulation.view(selected, panel=query.get("panel") == ["1"]))
    if parsed.path == "/api/birth":
        raw = parse_qs(parsed.query).get("id", [""])[0]
        if not raw.isascii() or not raw.isdecimal() or len(raw) > 12:
            return json_response(400, {"error": "Podaj numer ryby."})
        record = simulation.birth(int(raw))
        if record is None:
            return json_response(404, {"error": "Nie znaleziono tej ryby."})
        return json_response(200, record)
    english = parse_qs(parsed.query).get("lang") == ["en"]
    if parsed.path == "/rodowod.csv":
        name = "fish-lineage" if english else "rodowod-ryb"
        return 200, "text/csv; charset=utf-8", simulation.csv(english), {
            "Content-Disposition": f'attachment; filename="{name}.csv"',
        }
    if parsed.path == "/wizyty.csv":
        name = "matuzale-visits" if english else "wizyty-matuzale"
        return 200, "text/csv; charset=utf-8", simulation.visits_csv(english), {
            "Content-Disposition": f'attachment; filename="{name}.csv',
        }
    return json_response(404, {"error": "Brak takiej strony."})


def json_response(status, payload):
    return status, "application/json; charset=utf-8", encode(payload).encode(), {}


class AquariumServer(ThreadingHTTPServer):
    # Allow simultaneous browser assets, panel polling and local display requests.
    request_queue_size = 64


class AquariumHandler(BaseHTTPRequestHandler):
    def setup(self):
        self.request.settimeout(8)
        super().setup()

    def log_message(self, fmt, *args):
        if len(args) > 1 and str(args[1]).startswith(("4", "5")):
            super().log_message(fmt, *args)

    def respond(self, result):
        status, content_type, body, headers = result
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; form-action 'self'")
        for key, value in headers.items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        try:
            self.respond(get_route(self.server.simulation, self.path))
        except sqlite3.Error:
            self.respond(json_response(503, {"error": "Baza danych jest chwilowo niedostępna."}))

    def do_POST(self):
        origin = self.headers.get("Origin")
        if origin is not None and origin != "http://" + self.headers.get("Host", ""):
            self.respond(json_response(403, {"error": "Otwórz panel na adresie serwera akwarium."}))
            return
        operation = {"/api/settings": "settings", "/api/feed": "feed", "/api/visit": "visit",
                     "/api/experiment": "experiment", "/api/experiment/stop": "cancel",
                     "/api/weather": "weather", "/api/save": "save"}.get(self.path)
        if operation is None:
            self.respond(json_response(404, {"error": "Brak takiej operacji."}))
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 1 <= size <= 4096 or self.headers.get_content_type() != "application/json":
                raise ValueError("Potrzebne są dane JSON.")
            values = json.loads(self.rfile.read(size))
            result = self.server.simulation.change(operation, values)
            self.respond(json_response(200, result))
        except (ValueError, UnicodeDecodeError) as error:
            message = str(error) if type(error) is ValueError else "Niepoprawne dane JSON."
            self.respond(json_response(400, {"error": message}))
        except sqlite3.Error:
            self.respond(json_response(503, {"error": "Zapis nie powiódł się. Spróbuj ponownie."}))


def simulate_days(days, seed):
    tank = Aquarium("demo", seed, DEMO_START)
    founders = [fish["name"] for fish in tank.fish]
    min_pop = max_pop = len(tank.fish)
    remaining = days * DEMO_DAY_SECONDS
    while remaining > 1e-8:
        seconds = min(remaining, STEP)
        tank.advance(seconds)
        min_pop = min(min_pop, len(tank.fish))
        max_pop = max(max_pop, len(tank.fish))
        remaining -= seconds
    result = tank.view()
    records = [record for kind, record in tank.events if kind == "birth"]
    appearance = {"hue", "length", "tail", "pattern"}
    return {
        "doby_testowe": days, "ziarno": seed, "założyciele": founders, "obserwowana_populacja": [min_pop, max_pop],
        "automatyczne_karmienia": result["automatic_feeds"], "narodziny": result["births"],
        "zgony": result["deaths"], "przyczyny_smierci": result["death_causes"],
        "wizyty": result["visitor"]["count"],
        "z_rezerwy": result["rescues"], "z_nową_mutacją": result["mutants"],
        "z_mutacją_wyglądu": sum(bool(appearance.intersection(record["mutations"])) for record in records),
        "z_mutacją_połączenia": sum("synapse" in record["mutations"] for record in records),
        "ze_zmianą_budowy_sieci": result["network_growths"],
        "z_wagami_przejętymi_po_uczeniu": result["inherited_learning"],
        "największa_sieć": max(len(record["network"]["nodes"]) for record in records),
        "najwyższe_pokolenie": result["cohorts"][-1]["generation"], "pokolenia": result["cohorts"],
    }


def stop_on_signal(_signal, _frame):
    raise KeyboardInterrupt


def main():
    parser = argparse.ArgumentParser(description=label("Aquarium with inherited neural networks.", "Akwarium z dziedzicznymi sieciami neuronowymi."))
    parser.add_argument("--demo", action="store_true", help=label("Classic demo with a separate save and 22-second days.", "Doba testowa trwa 22 sekundy i ma osobny plik danych."))
    parser.add_argument("--weather-demo", action="store_true", help=label("Accelerated weather demo with a separate save.", "Przyspieszone demo pogody z osobnym zapisem."))
    parser.add_argument("--weather-station", action="store_true", help=label("Use weather observations from Gdańsk-Rębiechowo (EPGD).", "Pogoda ze stacji Gdańsk-Rębiechowo (EPGD)."))
    parser.add_argument("--learning", choices=("dynamic", "fixed"), default="dynamic",
                        help=label("Lifetime learning in weather mode. Both variants allow mutations.", "Uczenie w trakcie życia w demo pogody. Mutacje zachodzą w obu wariantach."))
    parser.add_argument("--simulate-days", type=int, metavar="N", help=label("Run N classic demo days and print results.", "Przebiegnij N dób testowych i wypisz wyniki."))
    parser.add_argument("--seed", type=int, default=54027, help=label("Random seed for a new population.", "Ziarno losowania przy tworzeniu nowej populacji."))
    parser.add_argument("--state", type=Path, help=label("SQLite database path.", "Ścieżka do bazy SQLite."))
    parser.add_argument("--bind", default="127.0.0.1", metavar=label("ADDRESS", "ADRES"), help=label("Panel listening address.", "Adres nasłuchiwania panelu."))
    parser.add_argument("--port", type=int, default=8765, help=label("Panel port.", "Port panelu."))
    parser.add_argument("--display", choices=("browser", "tft"), default="browser", help=label("Display output.", "Wyjście obrazu."))
    parser.add_argument("--tft-fps", type=int, default=12, help=label("Target TFT refresh rate.", "Docelowe odświeżanie TFT."))
    parser.add_argument("--tft-hz", type=int, default=8_000_000, help=label("TFT SPI clock up to 8 MHz.", "Zegar SPI sterownika TFT, do 8 MHz."))
    parser.add_argument("--tft-rotate", action="store_true", help=label("Rotate TFT by 180°.", "Obróć ekran TFT o 180°."))
    args = parser.parse_args()
    weather_enabled = args.weather_demo or args.weather_station
    if weather_enabled and args.simulate_days is not None:
        parser.error(label("Use the lab or badania_pogody.py for weather trials.", "Próby wielu dób z pogodą uruchamia badania_pogody.py."))
    if args.learning == "fixed" and not weather_enabled:
        parser.error(label("Learning options require weather mode.", "Wybór uczenia jest dostępny w akwarium z pogodą."))
    if args.simulate_days is not None:
        if args.simulate_days < 1:
            parser.error(label("Choose a positive number of days.", "Liczba dób testowych musi być dodatnia."))
        print(json.dumps(simulate_days(args.simulate_days, args.seed), ensure_ascii=False, indent=2))
        return 0
    if args.tft_fps < 1 or not 1 <= args.tft_hz <= 8_000_000:
        parser.error(label("Use a positive refresh rate and SPI clock up to 8 MHz.", "Podaj dodatnie odświeżanie oraz zegar SPI w zakresie do 8 MHz."))
    mode = "demo" if args.demo or args.weather_demo else "live"
    if weather_enabled and mode == "demo":
        filename = f"nori-pogoda-{args.learning}.sqlite3"
    elif args.weather_station:
        filename = f"nori-trojmiasto-{args.learning}.sqlite3"
    else:
        filename = "nori-ekosystem-test.sqlite3" if args.demo else "nori-ekosystem.sqlite3"
    path = args.state or ROOT / "dane" / filename
    store = None
    try:
        store = Store(path)
        saved = store.load()
        aquarium = Aquarium(mode, args.seed, DEMO_START if mode == "demo" else time.time(), saved,
                            weather_demo=weather_enabled, learning=args.learning)
        if args.weather_station:
            aquarium.set_weather("station")
        if weather_enabled and saved is None:
            aquarium.configure({**aquarium.settings, "ecosystem": True})
        store.save(aquarium, "startup")
        simulation = Simulation(aquarium, store)
        signal.signal(signal.SIGTERM, stop_on_signal)
        with ExitStack() as resources:
            server = resources.enter_context(AquariumServer((args.bind, args.port), AquariumHandler))
            server.simulation = simulation
            displays_errors = []
            display_stop = threading.Event()
            display = None
            if args.display == "tft":
                try:
                    from tft import DisplayLoop, hardware
                except ImportError as error:
                    raise OSError(label("TFT mode requires python3-pil and python3-numpy.", "Tryb TFT wymaga pakietów python3-pil i python3-numpy.")) from error
                shield = resources.enter_context(hardware(args.tft_hz))
                shield.initialize(args.tft_rotate)

                def display_failed(error):
                    displays_errors.append(error)
                    display_stop.set()

                display = DisplayLoop(shield, simulation.screen, args.tft_fps, display_failed)
            server.timeout = 0.25
            host, port = server.server_address
            status = label("demo", "testowy") if mode == "demo" else label("real time", "zegar rzeczywisty")
            print(f"Nori · http://{host}:{port} · {status}", flush=True)
            simulation.start()
            try:
                if display is not None:
                    display.thread.start()
                while not display_stop.is_set():
                    server.handle_request()
            except KeyboardInterrupt:
                pass
            finally:
                try:
                    if display is not None and display.thread.ident is not None:
                        display.close()
                finally:
                    simulation.close()
            if displays_errors:
                raise OSError(label("TFT display error · ", "Błąd wyświetlania TFT · ") + str(displays_errors[0]))
    except (OSError, ValueError, sqlite3.Error) as error:
        print("Nori · " + str(error), file=sys.stderr)
        return 1
    finally:
        if store is not None:
            store.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
