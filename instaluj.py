#!/usr/bin/env python3
"""Instalacja Nori na Raspberry Pi OS i uruchamianie krótkiej próby."""

import argparse
from pathlib import Path
import os
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, mkdtemp


PACKAGE = Path(__file__).resolve().parent
LANGUAGE = "pl" if os.environ.get("NORI_LANG") == "pl" else "en"
SERVICE = "akwarium.service"
SYSTEMD = ("systemctl", "--user")
LIVE_DB = "nori-ekosystem.sqlite3"
DEMO_DB = "nori-ekosystem-test.sqlite3"
PYTHON = "/usr/bin/python3"


def label(en, pl):
    return pl if LANGUAGE == "pl" else en


def run(*command, **kwargs):
    options = {"check": True, **kwargs}
    return subprocess.run(command, **options)


def service_query(action):
    return run(*SYSTEMD, action, "--quiet", SERVICE, check=False).returncode == 0


def replace_path(destination, *, content=None, link=None):
    with TemporaryDirectory(prefix=".nori-", dir=destination.parent) as staging:
        candidate = Path(staging) / destination.name
        if link is None:
            candidate.write_bytes(content)
        else:
            candidate.symlink_to(link)
        os.replace(candidate, destination)


def contents_of(path):
    if path.is_symlink():
        return {"link": os.readlink(path)}
    if path.exists():
        return {"content": path.read_bytes()}
    return None


def render_unit(display, dashboard=None):
    database = "nori-trojmiasto-dynamic.sqlite3" if dashboard else LIVE_DB
    flags = " --weather-station" if dashboard else ""
    companion = "Wants=nori-hdmi.service\n" if dashboard == "kms" else ""
    return f"""[Unit]
Description=Nori Laguna
{companion}
[Service]
Type=exec
WorkingDirectory=%h/akwarium-pi/program
Environment=NORI_LANG={LANGUAGE}
Environment=GPIOZERO_PIN_FACTORY=lgpio
Environment=PYTHONDONTWRITEBYTECODE=1
ExecStart=/usr/bin/python3 %h/akwarium-pi/program/akwarium.py --display {display}{flags} --state %h/akwarium-pi/dane/{database}
Restart=on-failure
RestartSec=4

[Install]
WantedBy=default.target
""".encode("utf-8")


def stage_release(source, target):
    source_files = ("akwarium.py", "model.py", "network.py", "ecosystem.py", "behavior.py", "body.py",
                    "weather.py", "stacja.py", "tft.py", "habitat.py", "profiles.py", "laboratory.py", "watch.py",
                    "watch_ssh.py", "web/lang.js", "web/family.js", "web/habitat.js", "web/lab.html", "web/lab.js",
                    "web/app.js", "web/index.html", "web/style.css", "web/nori.png", "web/nori.json",
                    "web/laguna.png", "web/laguna-ruch.png", "web/laguna-tablica.png", "web/laguna.json",
                    "swiatlo.py", "panel_hdmi.py", "web/swiatlo.js", "web/ryby.js", "web/ryby-tft.png", "web/laguna-promienie.png")
    if not all((source / filename).is_file() for filename in source_files):
        raise ValueError(label("Extract the entire ZIP including the program directory.", "Wypakuj cały ZIP, razem z katalogiem program."))
    versions = target / "wersje"
    versions.mkdir(parents=True, exist_ok=True)
    (target / "dane").mkdir(exist_ok=True)
    release = Path(mkdtemp(prefix="ekosystem-", dir=versions))
    try:
        shutil.copytree(source, release, dirs_exist_ok=True, ignore=shutil.ignore_patterns("__pycache__", "dane"))
        run(sys.executable, "-B", str(release / "akwarium.py"), "--simulate-days", "1",
            stdout=subprocess.DEVNULL)
    except BaseException:
        shutil.rmtree(release)
        raise
    return release


def dashboard_files(target, unit_dir, dashboard):
    native_unit = f"""[Unit]
Description=Nori HDMI
After=akwarium.service
PartOf=akwarium.service

[Service]
Environment=NORI_LANG={LANGUAGE}
ExecStart=/usr/bin/python3 %h/akwarium-pi/program/panel_hdmi.py --kms
Restart=on-failure
RestartSec=5
""".encode("utf-8")
    script = str(target / "program/panel_hdmi.py").replace("%", "%%")
    for special in ('\\', '"', '$', '`'):
        script = script.replace(special, '\\' + special)
    desktop_entry = f"""[Desktop Entry]
Type=Application
Name=Nori Laguna · HDMI
Exec=/usr/bin/env NORI_LANG={LANGUAGE} /usr/bin/python3 "{script}"
Terminal=false
"""
    return {unit_dir / "nori-hdmi.service": native_unit if dashboard == "kms" else None,
            unit_dir.parent.parent / "autostart/nori-laguna-hdmi.desktop":
                desktop_entry.encode("utf-8") if dashboard == "desktop" else None}


def install_service(target, unit_dir, release, display, start_now, dashboard=None):
    entry = target / "program"
    if entry.exists() and not entry.is_symlink():
        raise ValueError(label(f"Move {entry} before installing Nori.", f"Ścieżka {entry} jest zajęta. Przenieś ją przed instalacją."))
    unit_dir.mkdir(parents=True, exist_ok=True)
    unit = unit_dir / SERVICE
    saved_entry = contents_of(entry)
    saved_unit = contents_of(unit)
    companions = dashboard_files(target, unit_dir, dashboard)
    previous = {path: contents_of(path) for path in companions}
    was_active = service_query("is-active")
    was_enabled = service_query("is-enabled")
    try:
        if was_active:
            run(*SYSTEMD, "stop", SERVICE)
        replace_path(entry, link=os.path.relpath(release, target))
        replace_path(unit, content=render_unit(display, dashboard))
        for path, content in companions.items():
            if content:
                path.parent.mkdir(parents=True, exist_ok=True)
                replace_path(path, content=content)
            elif previous[path] is not None:
                path.unlink()
        run(*SYSTEMD, "daemon-reload")
        run(*SYSTEMD, "enable", SERVICE)
        if start_now:
            run(*SYSTEMD, "start", SERVICE)
    except (OSError, subprocess.CalledProcessError, KeyboardInterrupt):
        run(*SYSTEMD, "stop", SERVICE, check=False)
        if not was_enabled:
            run(*SYSTEMD, "disable", SERVICE, check=False)
        for path, saved in ((entry, saved_entry), (unit, saved_unit), *previous.items()):
            if saved is None:
                path.unlink(missing_ok=True)
            else:
                replace_path(path, **saved)
        run(*SYSTEMD, "daemon-reload", check=False)
        if was_enabled:
            run(*SYSTEMD, "enable", SERVICE, check=False)
        if was_active:
            run(*SYSTEMD, "start", SERVICE, check=False)
        raise


def prepare_system(display, user, dashboard=None):
    dependencies = ["python3", "tzdata"]
    if dashboard:
        dependencies.extend(("ca-certificates", "chromium" if dashboard == "desktop" else "python3-pygame"))
        if dashboard == "kms":
            dependencies.append("fonts-dejavu-core")
    if display == "tft":
        dependencies.extend(("raspi-config", "python3-pil", "python3-numpy", "python3-gpiozero", "python3-lgpio",
                             "python3-spidev"))
    run("sudo", "apt-get", "update")
    run("sudo", "apt-get", "install", "-y", *dependencies)
    if display == "browser":
        return True
    run("sudo", "raspi-config", "nonint", "do_spi", "0")
    missing_groups = []
    for name in (("gpio", "spi", "video", "render") if dashboard == "kms" else ("gpio", "spi")):
        existing = run("getent", "group", name, check=False, capture_output=True, text=True)
        if existing.returncode == 0 and int(existing.stdout.split(":")[2]) not in [os.getgid(), *os.getgroups()]:
            missing_groups.append(name)
    if missing_groups:
        run("sudo", "usermod", "-aG", ",".join(missing_groups), user)
    run(PYTHON, "-c", "from PIL import Image; import numpy, gpiozero, lgpio, spidev")
    device = Path("/dev/spidev0.0")
    return not missing_groups and device.is_char_device() and os.access(device, os.R_OK | os.W_OK)


def run_demo(target, display):
    script = target / "program" / "akwarium.py"
    if not script.is_file():
        raise ValueError(label("Run bash instaluj.sh first.", "Najpierw uruchom bash instaluj.sh."))
    was_active = service_query("is-active")
    if was_active:
        print(label("Pausing the live aquarium during the demo. It will resume when you exit.", "Na czas próby zatrzymuję działające akwarium. Po wyjściu wznowię je."), flush=True)
        run(*SYSTEMD, "stop", SERVICE)
    try:
        run(PYTHON, str(script), "--demo", "--display", display, "--state", str(target / "dane" / DEMO_DB))
    finally:
        if was_active:
            run(*SYSTEMD, "start", SERVICE)


def main():
    parser = argparse.ArgumentParser(description=label("Install Nori Laguna on Raspberry Pi OS or start a demo.", __doc__))
    parser.add_argument("--browser", "--przegladarka", dest="przegladarka", action="store_true", help=label("Show the aquarium in a browser on port 8765.", "Pokaż akwarium w przeglądarce na porcie 8765."))
    parser.add_argument("--demo", action="store_true", help=label("Use a separate demo save. Exit with Ctrl+C.", "Uruchom próbę z osobnym zapisem. Wyjdź przez Ctrl+C."))
    parser.add_argument("--two-screens", "--dwa-ekrany", dest="dwa_ekrany", action="store_true",
                        help=label("Weather aquarium on TFT with an HDMI dashboard and its own save.", "Akwarium pogodowe na TFT i panel po podłączeniu HDMI. Osobny zapis populacji."))
    args = parser.parse_args()
    if args.dwa_ekrany and (args.demo or args.przegladarka):
        parser.error(label("--two-screens requires live EPGD weather and a TFT.", "--dwa-ekrany uruchamia rzeczywiste akwarium ze stacją EPGD i ekranem TFT."))
    if sys.platform != "linux" or os.geteuid() == 0:
        parser.error(label("Run on Raspberry Pi OS as a regular user.", "Uruchom na Raspberry Pi OS ze zwykłego konta użytkownika."))
    target = Path.home() / "akwarium-pi"
    display = "browser" if args.przegladarka else "tft"
    try:
        run(*SYSTEMD, "show-environment", stdout=subprocess.DEVNULL)
        if args.demo:
            run_demo(target, display)
            return 0
        if (target / "program").exists() and not (target / "program").is_symlink():
            raise ValueError(label(f"User files already exist in {target / 'program'}.", f"Ścieżka {target / 'program'} jest już zajęta przez pliki użytkownika."))
        user = run("id", "-un", capture_output=True, text=True).stdout.strip()
        dashboard = None
        if args.dwa_ekrany:
            graphical = run("systemctl", "get-default", capture_output=True, text=True).stdout.strip() == "graphical.target"
            desktop = graphical and Path("/etc/systemd/system/display-manager.service").exists()
            dashboard = "desktop" if desktop else "kms"
        start_now = prepare_system(display, user, dashboard)
        release = stage_release(PACKAGE / "program", target)
        configuration = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
        if not configuration.is_absolute():
            configuration = Path.home() / ".config"
        run("sudo", "loginctl", "enable-linger", user)
        install_service(target, configuration / "systemd" / "user", release, display, start_now, dashboard)
        if dashboard == "desktop" and start_now and (os.environ.get("WAYLAND_DISPLAY") or os.environ.get("DISPLAY")):
            subprocess.Popen([PYTHON, str(target / "program/panel_hdmi.py")], start_new_session=True,
                             stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except KeyboardInterrupt:
        print(label("Stopped.", "Zakończono."))
        return 130
    except (ValueError, OSError, subprocess.CalledProcessError) as error:
        print(f"Nori — {error}", file=sys.stderr)
        return 1
    print(label(f"Nori installed in {target}. Saves are in {target / 'dane'}.", f"Nori zainstalowane w {target}. Zapisy są w {target / 'dane'}."))
    if start_now:
        print(label("Service started. Check it with systemctl --user status akwarium.service.", "Uruchomiono usługę. Jej stan sprawdzisz poleceniem systemctl --user status akwarium.service."))
    else:
        print(label("Autostart enabled. Reboot with sudo reboot to apply SPI and permissions.", "Autostart włączony. Uruchom ponownie Pi przez sudo reboot, żeby wczytać SPI i uprawnienia."))
    return 0


if __name__ == "__main__":
    sys.exit(main())
