"""Synthetic account tests only. No external transport, browser or account secrets."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

import httpx

from aurex import browser_fixture as web
from aurex.core import Denied, authorize


class FixtureTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.site = web.Site()
        self.fx = web.Fixture(self.root, self.site)
        clock = patch.object(web.time, "time", return_value=1000)
        self.now = clock.start()
        self.addCleanup(clock.stop)

    def test_offline_login_reopen_and_minimal_result(self):
        with patch("socket.getaddrinfo", side_effect=AssertionError), \
                patch("socket.socket.connect", side_effect=AssertionError):
            self.assertEqual(self.fx.enroll("alpha"), {"status": "ready"})
            again = web.Fixture(self.root, self.site)
            self.assertEqual(again.read("alpha"), {"status": "ok", "count": 2})
            self.assertEqual(self.site.calls, 2)

    def test_no_ambient_access_or_live_permission(self):
        with self.assertRaises(Denied):
            self.fx.read("alpha")
        for name in ("../alpha", "owner", "ALPHA", True, None):
            with self.assertRaises(ValueError):
                self.fx.enroll(name)
        for action in ("publish", "message", "purchase", "login", "web.fixture"):
            with self.assertRaises(Denied):
                authorize(action)
        self.assertEqual(self.site.calls, 0)

    def test_exact_origin_destination_and_operation(self):
        for method, url in (("GET", "https://fixture.invalid.evil.invalid/inbox"),
                            ("GET", "http://fixture.invalid/inbox"),
                            ("GET", "https://fixture.invalid:8443/inbox"),
                            ("GET", "https://fixture.invalid/inbox?next=x"),
                            ("GET", "https://fixture.invalid/inbox#x"),
                            ("POST", "https://fixture.invalid/inbox"),
                            ("GET", "https://fixture.invalid/publish")):
            with self.assertRaises(Denied):
                web.validate(httpx.Request(method, url))
        with self.assertRaises(Denied):
            web.validate(httpx.Request("GET", web.ORIGIN+"/inbox", headers={"Host": "other.invalid"}))

    def test_dpapi_binding_tamper_and_redaction(self):
        with patch.object(web, "_seal", wraps=web._seal) as seal, self.assertLogs("httpx", "INFO") as logs:
            result = self.fx.enroll("alpha")
            self.fx.read("alpha")
        raw = seal.call_args.args[-1]
        self.assertIsInstance(raw, bytes)
        self.assertNotIn(raw, self.fx.path.read_bytes())
        self.assertNotIn(raw.decode(), repr((result, logs.output, self.fx, self.site)))
        with closing(sqlite3.connect(self.fx.path)) as db:
            blob = db.execute("SELECT blob FROM sessions").fetchone()[0]
        self.assertNotIn(raw, blob)
        with self.assertRaises(Denied):
            web._open("beta", blob)
        with self.assertRaises(Denied):
            web._open("alpha", blob[:-1])

    def test_cross_account_copy_never_dispatches(self):
        self.fx.enroll("alpha")
        self.fx.enroll("beta")
        with closing(sqlite3.connect(self.fx.path)) as db:
            db.execute("UPDATE sessions SET blob=(SELECT blob FROM sessions WHERE account='alpha') WHERE account='beta'")
            db.commit()
        with self.assertRaises(Denied):
            self.fx.read("beta")
        self.assertEqual(self.site.calls, 2)
        self.assertEqual(self.fx.read("alpha")["count"], 2)

    def test_expired_or_rolled_back_clock_stops_before_call(self):
        self.fx.enroll("alpha")
        self.fx.enroll("beta")
        self.now.return_value = 999
        with self.assertRaises(Denied):
            self.fx.read("alpha")
        self.now.return_value = 1060
        with self.assertRaises(Denied):
            self.fx.read("beta")
        self.assertEqual(self.site.calls, 2)

    def test_challenge_denial_redirect_and_contract_change_stop(self):
        for mode in ("challenge", "denied", "redirect", "changed", "oversize", "expired"):
            with self.subTest(mode=mode):
                self.site.mode = "ok"
                self.fx.enroll("alpha")
                self.site.mode = mode
                self.assertEqual(self.fx.read("alpha"), {"status": "stopped", "reason": mode})
                calls = self.site.calls
                with self.assertRaises(Denied):
                    self.fx.read("alpha")
                self.assertEqual(self.site.calls, calls)
                self.fx.reset("alpha")

    def test_pending_after_interrupt_requires_explicit_reset(self):
        self.fx.enroll("alpha")
        with patch.object(self.site, "handle", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                self.fx.read("alpha")
        again = web.Fixture(self.root, self.site)
        with self.assertRaises(Denied):
            again.read("alpha")
        with self.assertRaises(Denied):
            again.enroll("alpha")
        self.assertEqual(self.site.calls, 1)
        again.reset("alpha")
        self.assertEqual(again.enroll("alpha"), {"status": "ready"})

    def test_concurrent_budget_and_cleanup(self):
        self.fx.enroll("alpha")
        def run(_):
            try:
                return self.fx.read("alpha")["status"]
            except Denied:
                return "blocked"
        with ThreadPoolExecutor(4) as pool:
            results = list(pool.map(run, range(8)))
        self.assertEqual(results.count("ok"), 3)
        self.assertEqual(self.site.calls, 4)
        self.fx.reset("alpha")
        with closing(sqlite3.connect(self.fx.path)) as db:
            self.assertEqual(db.execute("SELECT count(*) FROM sessions").fetchone()[0], 0)

    def test_unexpected_failure_does_not_expose_response(self):
        self.fx.enroll("alpha")
        with patch.object(self.site, "handle", side_effect=RuntimeError("private data")):
            self.assertEqual(self.fx.read("alpha"), {"status": "stopped", "reason": "interrupted"})
        with self.assertRaises(Denied):
            self.fx.read("alpha")

    def test_foreign_database_preserved(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root)/self.fx.path.name
            with closing(sqlite3.connect(path)) as db:
                db.execute("CREATE TABLE unrelated (id INTEGER)")
            before = path.read_bytes()
            with self.assertRaises(Denied):
                web.Fixture(Path(root), self.site)
            self.assertEqual(before, path.read_bytes())
