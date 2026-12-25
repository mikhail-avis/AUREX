import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from aurex.inference.scheduler import Request, Scheduler


class SchedulerObservationTests(unittest.TestCase):
    def test_metrics_refresh_without_taking_a_write_lock(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "scheduler.sqlite"
            reader = Scheduler(state_path=path)
            writer = Scheduler(state_path=path)
            writer.put(Request("observed", "nexus", "fixture", 8))
            statements = []
            connect = sqlite3.connect

            def traced(*args, **kwargs):
                db = connect(*args, **kwargs)
                db.set_trace_callback(statements.append)
                return db

            with patch("aurex.inference.scheduler.sqlite3.connect", side_effect=traced):
                self.assertEqual(reader.metrics()["nexus"]["queued"], 1)
            operations = [statement.strip().upper() for statement in statements]
            self.assertIn("BEGIN", operations)
            self.assertNotIn("BEGIN IMMEDIATE", operations)
            self.assertFalse(any(s.startswith(("UPDATE ", "INSERT ", "DELETE ")) for s in operations))
            request = writer.take()
            writer.complete(request, 100, 1, 1)
            self.assertEqual(reader.metrics()["nexus"]["completed"], 1)
