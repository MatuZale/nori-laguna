"""Hot-plug monitor for the local aquarium. The SPI screen runs independently."""

import argparse
from datetime import datetime
import fcntl
import json
import os
from pathlib import Path
import shutil
import signal
import subprocess
from tempfile import TemporaryDirectory
from threading import Event
from urllib.request import urlopen
from zoneinfo import ZoneInfo


URL = "http://127.0.0.1:8765"
WARSAW = ZoneInfo("Europe/Warsaw")
PHASES = {"clear": "Bezchmurnie", "no_significant_cloud": "Brak istotnych chmur", "cloudy": "Lekkie zachmurzenie",
          "broken": "Duże zachmurzenie", "overcast": "Całkowite zachmurzenie", "snow": "Śnieg", "sleet": "Deszcz ze śniegiem",
          "rain": "Deszcz", "drizzle": "Mżawka", "ice": "Opad lodowy", "fog": "Mgła", "mist": "Zamglenie",
          "storm": "Burza", "near_storm": "Burza w pobliżu", "precip": "Opad", "unknown_sky": "Brak danych o chmurach",
          "freezing_rain": "Marznący deszcz", "freezing_drizzle": "Marznąca mżawka", "blowing_snow": "Zamieć śnieżna"}


ENGLISH = {
    "Populacja": "Population", "Najwyższe pokolenie": "Highest generation",
    "Narodziny / zgony": "Births / deaths", "Pogoda": "Weather", "Cykl dobowy": "Day and night",
    "Temperatura / wiatr": "Temperature / wind", "Źródło pogody": "Weather source",
    "Symulowana · brak świeżego pomiaru": "Simulated · no fresh observation",
    "Ostatni pomiar EPGD": "Last EPGD observation", "W głębi / w zamku": "Deep / in castle",
    "Stan zapisu": "Save status", "Zapis działa": "Saving normally", "Błąd · ponawianie": "Error · retrying",
    "Ostatni zapis": "Last save", "Następna próba": "Next attempt",
    "Bezchmurnie": "Clear", "Brak istotnych chmur": "No significant clouds", "Lekkie zachmurzenie": "Partly cloudy",
    "Duże zachmurzenie": "Mostly cloudy", "Całkowite zachmurzenie": "Overcast", "Śnieg": "Snow",
    "Deszcz ze śniegiem": "Sleet", "Deszcz": "Rain", "Mżawka": "Drizzle", "Opad lodowy": "Ice pellets",
    "Mgła": "Fog", "Zamglenie": "Mist", "Burza": "Storm", "Burza w pobliżu": "Storm nearby",
    "Opad": "Precipitation", "Brak danych o chmurach": "Cloud cover unavailable", "Marznący deszcz": "Freezing rain",
    "Marznąca mżawka": "Freezing drizzle", "Zamieć śnieżna": "Blowing snow",
}


def connected(root=Path("/sys/class/drm")):
    for path in root.glob("card*-HDMI-*/status"):
        try:
            if path.read_text().strip() == "connected":
                return True
        except OSError:
            continue
    return False


def stop_browser(process):
    if process and process.poll() is None:
        process.terminate()
        try:
            process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()


def desktop(stop):
    address = URL + "/hdmi" + ("?lang=pl" if os.environ.get("NORI_LANG") == "pl" else "")
    browser = shutil.which("chromium") or shutil.which("chromium-browser")
    if not browser:
        raise RuntimeError("Panel HDMI wymaga Chromium.")
    with TemporaryDirectory(prefix="nori-hdmi-") as profile:
        process = None
        try:
            while not stop.is_set():
                if not connected():
                    stop_browser(process)
                    process = None
                elif process is None or process.poll() is not None:
                    try:
                        with urlopen(address, timeout=2):
                            pass
                    except OSError:
                        stop.wait(2)
                        continue
                    process = subprocess.Popen([browser, "--start-maximized", "--disable-gpu", "--no-first-run",
                                                "--noerrdialogs", "--user-data-dir=" + profile, address])
                stop.wait(3)
        finally:
            stop_browser(process)


def local_time(timestamp):
    return datetime.fromtimestamp(timestamp, WARSAW).strftime("%d.%m %H:%M:%S") if timestamp else "—"


def panel_rows(state, language="pl"):
    storage = state["storage"]
    sky = state.get("weather") or {}
    station = sky.get("station") or {}
    rows = [("Populacja", str(state["population"])), ("Najwyższe pokolenie", "G" + str(state["cohorts"][-1]["generation"])),
            ("Narodziny / zgony", f"{state['births']} / {state['deaths']}"),
            ("Pogoda", PHASES.get(sky.get("phase"), "Cykl dobowy"))]
    if station and station["fresh"]:
        rows.append(("Gdańsk-Rębiechowo · EPGD", local_time(station["at"])))
        if station["temp"] is not None and station["wind_kt"] is not None:
            rows.append(("Temperatura / wiatr", f"{station['temp']:g} °C / {station['wind_kt'] * 1.852:.0f} km/h"))
    elif station:
        rows.append(("Źródło pogody", "Symulowana · brak świeżego pomiaru"))
        if station["at"] is not None:
            rows.append(("Ostatni pomiar EPGD", local_time(station["at"])))
    if sky:
        rows.append(("W głębi / w zamku", f"{sky['deep']} / {sky['inside']}"))
    rows.extend([("Stan zapisu", "Zapis działa" if storage["ok"] else "Błąd · ponawianie"),
                 ("Ostatni zapis", local_time(storage["last"]["at"]) if storage["last"] else "—"),
                 ("Następna próba", local_time(storage["next_at"]))])
    if language == "en":
        return [(ENGLISH.get(name, name), ENGLISH.get(value, value)) for name, value in rows]
    return rows


def screen_state(state):
    local = datetime.fromisoformat(state["clock"])
    sky = state.get("weather") or {}
    hour = sky.get("sky_hour", local.hour + local.minute / 60 + local.second / 3600)
    visible = [fish for fish in state["fish"] if fish["visible"]]
    if shark := state.get("shark"):
        visible.append(shark)
    return {"hour": hour, "day_hour": hour, "motion": state["motion"], "weather": sky, "food": state["food"],
            "ascii_fish": state.get("ascii_fish"), "habitat": state.get("habitat"),
            "gulls": state["gulls"], "billboard": state["billboard"],
            "fish": [tuple(f[k] for k in ("id", "sprite", "x", "y", "heading", "age", "traits")) for f in visible],
            "gait": {f["id"]: (f["speed"], f["hiding"]) for f in visible},
            "locomotion": {f["id"]: f["locomotion"] for f in visible if f.get("locomotion")},
            "bites": {f["id"]: f["last_bite"]["at"] for f in visible if f.get("last_bite")}}


def kms(stop, driver="kmsdrm"):
    language = "pl" if os.environ.get("NORI_LANG") == "pl" else "en"
    heading = "Nori · Akwarium ewolucyjne" if language == "pl" else "Nori · Evolutionary aquarium"
    offline = "Oczekiwanie na połączenie z akwarium" if language == "pl" else "Waiting for the aquarium"
    # Raspberry Pi OS Lite has no desktop session. SDL opens the connected DRM output directly.
    while not connected():
        if stop.wait(3):
            return
    os.environ["SDL_VIDEODRIVER"] = driver
    import pygame
    from tft import Scene

    scene = Scene()
    pygame.font.init()
    title = pygame.font.SysFont("dejavusans", 33)
    label = pygame.font.SysFont("dejavusans", 15)
    value = pygame.font.SysFont("dejavusans", 19)
    canvas = pygame.Surface((1120, 620))
    screen = None
    try:
        while not stop.is_set():
            if not connected():
                pygame.display.quit()
                screen = None
                stop.wait(3)
                continue
            try:
                if screen is None:
                    pygame.display.init()
                    screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
                    pygame.mouse.set_visible(False)
                pygame.event.pump()
                canvas.fill("#0a2029")
                canvas.blit(title.render(heading, True, "#e1f3f0"), (28, 16))
                try:
                    with urlopen(URL + "/api/state?panel=1", timeout=2) as reply:
                        state = json.load(reply)
                    frame = scene.render(screen_state(state)).convert("RGB")
                    fish = pygame.image.fromstring(frame.tobytes(), frame.size, "RGB")
                    canvas.blit(pygame.transform.scale(fish, (672, 448)), (28, 84))
                    for i, (name, reading) in enumerate(panel_rows(state, language)):
                        y = 75 + i * 51
                        canvas.blit(label.render(name, True, "#a9c5c6"), (730, y))
                        canvas.blit(value.render(reading, True, "#e1f3f0"), (730, y + 18))
                except (OSError, ValueError):
                    canvas.blit(value.render(offline, True, "#edc889"), (28, 94))
                w, h = screen.get_size()
                scale = min(w / canvas.get_width(), h / canvas.get_height())
                size = (round(canvas.get_width() * scale), round(canvas.get_height() * scale))
                screen.fill("#0a2029")
                screen.blit(pygame.transform.scale(canvas, size), ((w - size[0]) // 2, (h - size[1]) // 2))
                pygame.display.flip()
            except pygame.error:
                pygame.display.quit()
                screen = None
                stop.wait(2)
            stop.wait(1)
    finally:
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--kms", action="store_true", help="HDMI na Raspberry Pi OS Lite")
    args = parser.parse_args()
    stop = Event()
    for sig in (signal.SIGTERM, signal.SIGINT):
        signal.signal(sig, lambda *_: stop.set())
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR") or Path.home() / ".cache/nori-laguna")
    runtime.mkdir(exist_ok=True, parents=True)
    with (runtime / "nori-panel-hdmi.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        (kms if args.kms else desktop)(stop)


if __name__ == "__main__":
    main()
