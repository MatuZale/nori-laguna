"""Local read-only Nori viewer for a loopback connection or an SSH tunnel."""

import argparse
from http.client import HTTPConnection, HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import subprocess
from urllib.parse import urlsplit


WEB = Path(__file__).resolve().parent / "web"
ASSETS = {
    "text/javascript; charset=utf-8": ("app.js", "family.js", "habitat.js", "lang.js", "swiatlo.js", "ryby.js"),
    "text/css; charset=utf-8": ("style.css",),
    "application/json": ("nori.json", "laguna.json"),
    "image/png": ("nori.png", "laguna.png", "laguna-ruch.png", "laguna-tablica.png", "laguna-promienie.png"),
}
STATIC = {"/" + name: (name, mime) for mime, names in ASSETS.items() for name in names}
FIELDS = ("id", "sprite", "x", "y", "heading", "age", "traits", "speed", "hiding", "locomotion", "effort",
          "visible", "last_bite", "motor")
DASHBOARD = ("mode", "motion", "clock", "billboard", "gulls", "food", "population", "present", "bounds",
             "births", "deaths", "mutants", "rescues", "automatic_feeds", "network_growths", "inherited_learning",
             "storage", "storage_ok", "weather", "habitat", "next_feed", "ascii_fish")


def public_state(data):
    def pose(fish):
        return {key: fish[key] for key in FIELDS if key in fish}

    view = {key: data[key] for key in DASHBOARD if key in data}
    view["cohorts"] = [{"generation": data["cohorts"][-1]["generation"]}]
    view["fish"] = [pose(fish) for fish in data["fish"] if fish["visible"]]
    if data.get("shark"):
        view["shark"] = pose(data["shark"])
    return view


def read_aquarium(port):
    # No client-controlled upstream address, method, headers or query parameters.
    connection = HTTPConnection("127.0.0.1", port, timeout=3)
    try:
        connection.request("GET", "/api/state?panel=1")
        response = connection.getresponse()
        if response.status != 200:
            raise OSError("Aquarium unavailable")
        return public_state(json.loads(response.read(2_000_000)))
    finally:
        connection.close()


class ViewerServer(ThreadingHTTPServer):
    # Serve can open a whole page's assets in parallel over a single HTTP/2 session.
    request_queue_size = 64


class Viewer(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    timeout = 20

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, content=b"", mime="text/plain"):
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'; form-action 'none'")
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def do_GET(self):
        if self.server.owner and self.headers.get("Tailscale-User-Login") != self.server.owner:
            return self.reply(403)
        path = urlsplit(self.path).path
        if path in ("/", "/hdmi"):
            html = (WEB / "index.html").read_bytes().replace(b"<body>", b'<body class="watch">')
            return self.reply(200, html, "text/html; charset=utf-8")
        if path in STATIC:
            name, mime = STATIC[path]
            return self.reply(200, (WEB / name).read_bytes(), mime)
        if path != "/api/state":
            return self.reply(404)
        try:
            frame = self.server.source()
        except (OSError, HTTPException, ValueError, TypeError, IndexError, KeyError):
            return self.reply(503, b'{"error":"Aquarium offline"}', "application/json")
        return self.reply(200, json.dumps(frame, separators=(",", ":")).encode(), "application/json")

    def do_POST(self):
        self.close_connection = True
        self.reply(405)


def owner_login():
    status = json.loads(subprocess.check_output(["tailscale", "status", "--json"], timeout=8))
    login = status["User"][str(status["Self"]["UserID"])]["LoginName"]
    if status["BackendState"] != "Running" or not login:
        raise ValueError("Sign in to Tailscale first.")
    return login


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8766)
    parser.add_argument("--upstream", type=int, default=8765, help="Local aquarium or SSH tunnel port")
    parser.add_argument("--tailscale-owner", action="store_true", help="Require the local Tailscale user's Serve identity")
    parser.add_argument("--ssh-host", help="user@host with a restricted frame-only key")
    parser.add_argument("--key", type=Path)
    parser.add_argument("--known-hosts", type=Path)
    args = parser.parse_args()
    if args.upstream == args.port or not all(0 < port <= 65535 for port in (args.upstream, args.port)):
        parser.error("Choose distinct ports from 1 to 65535.")
    owner = owner_login() if args.tailscale_owner else None
    stream = None
    if args.ssh_host:
        if not args.key or not args.known_hosts:
            parser.error("Provide --key and --known-hosts for the read-only SSH connection.")
        from watch_ssh import FrameStream
        stream = FrameStream(args.ssh_host, args.key, args.known_hosts)
    with ViewerServer(("127.0.0.1", args.port), Viewer) as server:
        server.owner = owner
        server.source = (lambda: public_state(stream.read())) if stream else (lambda: read_aquarium(args.upstream))
        print(f"Nori viewer at http://127.0.0.1:{args.port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
        finally:
            if stream:
                stream.close()


if __name__ == "__main__":
    main()
