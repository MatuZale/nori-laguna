"""Verify that interruption during a write restores the previous complete aquarium."""

import os
from pathlib import Path
import signal
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from akwarium import Aquarium, DEMO_START, Simulation, Store


def interrupt_transaction(path):
    store = Store(path)
    tank = Aquarium("demo", 0, DEMO_START, store.load(), weather_demo=True)
    tank.feed(False)

    def interrupt(statement):
        # A feeding row has been inserted. Its snapshot and the commit are still pending.
        if statement.startswith("INSERT INTO snapshot"):
            os.kill(os.getpid(), signal.SIGKILL)

    store.db.set_trace_callback(interrupt)
    store.save(tank, "feed")


class CheckpointTests(unittest.TestCase):
    def test_interrupted_write_keeps_previous_population_and_events(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "test.sqlite3"
            store = Store(path)
            tank = Aquarium("demo", 7, DEMO_START, weather_demo=True)
            for _ in range(90):
                tank.advance(.1)
            store.save(tank)
            previous = store.load()
            counts = store.db.execute("SELECT COUNT(*) FROM feedings").fetchone()
            saved = store.last_save
            store.close()
            result = subprocess.run([sys.executable, __file__, "--interrupt", str(path)])
            self.assertEqual(result.returncode, -signal.SIGKILL)
            store = Store(path)
            try:
                self.assertEqual(store.db.execute("PRAGMA integrity_check").fetchone(), ("ok",))
                self.assertEqual(store.db.execute("SELECT COUNT(*) FROM feedings").fetchone(), counts)
                self.assertEqual(store.last_save, saved)
                restored = Aquarium("demo", 0, DEMO_START, store.load(), weather_demo=True)
                self.assertEqual(restored.data, previous)
            finally:
                store.close()

    def test_failed_write_does_not_advance_the_displayed_time(self):
        with TemporaryDirectory() as directory:
            store = Store(Path(directory) / "test.sqlite3")
            try:
                tank = Aquarium("demo", 7, DEMO_START, weather_demo=True)
                store.save(tank)
                simulation = Simulation(tank, store)
                saved = store.last_save
                with patch.object(store, "save", side_effect=sqlite3.OperationalError("test")), self.assertRaises(sqlite3.Error):
                    simulation.change("save", {})
                status = simulation.view()["storage"]
                self.assertFalse(status["ok"])
                self.assertEqual(status["last"], saved)
                self.assertTrue(simulation.change("save", {})["ok"])
            finally:
                store.close()


if __name__ == "__main__":
    if sys.argv[1:2] == ["--interrupt"]:
        interrupt_transaction(Path(sys.argv[2]))
    else:
        unittest.main()
