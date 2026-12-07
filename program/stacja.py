"""Observed weather for the Gdańsk-Rębiechowo station and its local daylight."""

import calendar
from datetime import datetime, timezone
import json
from math import acos, cos, degrees, isfinite, pi, radians, sin, tan
from pathlib import Path
import ssl
import sys
from urllib.request import Request, urlopen


ICAO = "EPGD"
NAME = "Gdańsk-Rębiechowo"
URL = "https://aviationweather.gov/api/site/metar?ids=EPGD&format=json"
REFRESH = 600
RETRY = 120
MAX_AGE = 2 * 3600
COVER = {"CLR": 0, "SKC": 0, "NSC": .04, "NCD": .04, "FEW": .20, "SCT": .46,
         "BKN": .76, "OVC": 1.0, "VV": .98}


def number(value):
    return value if type(value) in (int, float) and isfinite(value) else None


def decode(report):
    """Translate present conditions. Trend forecasts and remarks in rawOb are excluded."""
    at = number(report.get("obsTime"))
    if report.get("icaoId") != ICAO or at is None:
        raise ValueError("Brak obserwacji EPGD.")
    groups = report.get("clouds") or []
    raw = report.get("rawOb") or ""
    present = report.get("wxString") or ""
    if not isinstance(groups, list) or not isinstance(raw, str) or not isinstance(present, str):
        raise ValueError("Nieznany format obserwacji METAR.")
    layers = [report.get("cover"), *(layer.get("cover") for layer in groups
                                     if isinstance(layer, dict))]
    cloud = max((COVER[layer] for layer in layers if isinstance(layer, str) and layer in COVER), default=None)
    if cloud is None:
        for token in raw.split():
            if token in ("TEMPO", "BECMG", "NOSIG", "RMK"):
                break
            if token == "CAVOK":
                cloud = .04
                break
    tokens = present.split()
    local = [token for token in tokens if not token.lstrip("+-").startswith("VC")]
    falling = [token for token in local if not token.lstrip("+-").startswith(("BL", "DR"))]
    thunder = any("TS" in token for token in tokens)

    def amount(codes):
        return max((.30 if token.startswith("-") else .92 if token.startswith("+") else .60
                    for token in falling if any(code in token for code in codes)), default=0.0)

    drizzle = amount(("DZ",)) * .56
    rain = max(drizzle, amount(("RA",)))
    other_precip = amount(("UP",))
    snow = amount(("SN", "SG", "IC"))
    ice = amount(("GR", "GS", "PL"))
    fog = any("FG" in token or "BR" in token for token in local)
    if thunder:
        phase = "storm" if any("TS" in token for token in local) else "near_storm"
    elif ice:
        phase = "ice"
    elif snow:
        phase = "sleet" if rain else "snow"
    elif rain:
        if any("FZ" in token for token in falling):
            phase = "freezing_drizzle" if rain == drizzle else "freezing_rain"
        else:
            phase = "drizzle" if rain == drizzle else "rain"
    elif any("BLSN" in token or "DRSN" in token for token in local):
        phase = "blowing_snow"
    elif other_precip:
        phase = "precip"
    elif fog:
        phase = "fog" if any("FG" in token for token in local) else "mist"
    elif cloud is None:
        phase = "unknown_sky"
    else:
        phase = ("overcast" if cloud >= .95 else "broken" if cloud >= .70 else "cloudy" if cloud >= .15
                 else "no_significant_cloud" if cloud else "clear")
    wind = number(report.get("wspd"))
    gust = number(report.get("wgst"))
    # Modelled ripples from measured wind (knots) and precipitation. A dry thunderstorm adds no raindrops.
    wind_load = min(.78, max(0.0, (max(wind or 0, .75 * (gust or 0)) - 4) / 35))
    surface = min(1.0, max(rain, .24 * snow, .63 * ice, .45 * other_precip) + wind_load * .64)
    veil = max(.44 if cloud is None else cloud, .70 if fog else 0)
    return {"at": at, "phase": phase, "cloud": veil, "rain": rain, "snow": snow, "ice": ice,
            "thunder": thunder, "surface": surface, "temp": number(report.get("temp")), "wind_kt": wind}


def fresh(report, now):
    return bool(report and -300 <= now - report["at"] <= MAX_AGE)


def fetch():
    request = Request(URL, headers={"User-Agent": "Nori-Laguna/1.0 (local aquarium)", "Accept": "application/json"})
    context = ssl.create_default_context()
    if sys.platform == "darwin" and not context.get_ca_certs() and Path("/etc/ssl/cert.pem").is_file():
        context.load_verify_locations("/etc/ssl/cert.pem")
    with urlopen(request, timeout=7, context=context) as reply:
        if reply.status == 204:
            raise ValueError("Stacja nie udostępniła pomiaru.")
        rows = json.load(reply)
    if not isinstance(rows, list):
        raise ValueError("Nieznany format obserwacji.")
    reports = [decode(row) for row in rows if isinstance(row, dict) and row.get("icaoId") == ICAO
               and number(row.get("obsTime")) is not None]
    if not reports:
        raise ValueError("Brak obserwacji EPGD.")
    return max(reports, key=lambda report: report["at"])


def sky_hour(timestamp):
    """Map the station's sunrise and sunset to the two endpoints of the aquarium's sun arc."""
    utc = datetime.fromtimestamp(timestamp, timezone.utc)
    hour = utc.hour + utc.minute / 60 + utc.second / 3600
    gamma = 2 * pi * (utc.timetuple().tm_yday - 1 + (hour - 12) / 24) / (365 + calendar.isleap(utc.year))
    equation = 229.18 * (.000075 + .001868 * cos(gamma) - .032077 * sin(gamma)
                         - .014615 * cos(2 * gamma) - .040849 * sin(2 * gamma))
    dec = (.006918 - .399912 * cos(gamma) + .070257 * sin(gamma) - .006758 * cos(2 * gamma)
           + .000907 * sin(2 * gamma) - .002697 * cos(3 * gamma) + .00148 * sin(3 * gamma))
    lat = radians(54.377)
    half_day = degrees(acos(cos(radians(90.833)) / (cos(lat) * cos(dec)) - tan(lat) * tan(dec))) / 15
    solar_hour = (hour + (equation + 4 * 18.466) / 60) % 24
    since_rise = (solar_hour - (12 - half_day)) % 24
    day = 2 * half_day
    if since_rise <= day:
        return 5.5 + 15.3 * since_rise / day
    return (20.8 + 8.7 * (since_rise - day) / (24 - day)) % 24
