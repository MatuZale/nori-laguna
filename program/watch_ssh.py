"""Fetch one frame over a dedicated SSH session with an enforced read-only command."""

import json
import os
from pathlib import Path
import select
import subprocess
from threading import Lock
from time import monotonic


class FrameStream:
    def __init__(self, host, key, known_hosts):
        if not host or host.startswith("-"):
            raise ValueError("Invalid host")
        self.command = ["/usr/bin/ssh", "-F", "/dev/null", "-T", "-i", str(Path(key).expanduser()),
                        "-o", "BatchMode=yes", "-o", "IdentitiesOnly=yes", "-o", "ConnectTimeout=5",
                        "-o", "StrictHostKeyChecking=yes", "-o", f'UserKnownHostsFile="{known_hosts}"',
                        "-o", "ServerAliveInterval=20", "-o", "ServerAliveCountMax=2", host,
                        "exit 1"]  # An unrestricted key must fail instead of starting a shell.
        self.process = None
        self.lock = Lock()
        self.retry_after = 0

    def close(self):
        if self.process is not None:
            proc, self.process = self.process, None
            proc.stdin.close()
            proc.stdout.close()
            if proc.poll() is None:
                proc.terminate()
                try:
                    proc.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    proc.wait()

    def read(self):
        with self.lock:
            if monotonic() < self.retry_after:
                raise OSError("Waiting for the Pi")
            try:
                if self.process is None or self.process.poll() is not None:
                    self.close()
                    self.process = subprocess.Popen(self.command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                                    stderr=subprocess.DEVNULL, bufsize=0)
                self.process.stdin.write(b"frame\n")
                data = bytearray()
                deadline = monotonic() + 8
                stream = self.process.stdout
                while len(data) < 2_000_000:
                    timeout = deadline - monotonic()
                    if timeout <= 0 or not select.select([stream], [], [], timeout)[0]:
                        raise TimeoutError("Frame timed out")
                    chunk = os.read(stream.fileno(), 65536)
                    if not chunk:
                        raise OSError("SSH ended")
                    data.extend(chunk)
                    if data.endswith(b"\n"):
                        if not data.strip():
                            raise OSError("No frame")
                        return json.loads(data)
                raise ValueError("Frame too large")
            except (OSError, ValueError):
                self.retry_after = monotonic() + 4
                self.close()
                raise
