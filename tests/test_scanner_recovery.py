"""Scanner claim fencing and process-bound recovery contracts."""
import tempfile
import unittest
from pathlib import Path
from aurex import core

class ScannerRecoveryTests(unittest.TestCase):
    def test_active_claim_cannot_be_replaced_after_cooldown(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            token=store.claim(100)
            with self.assertRaises(core.Denied):
                store.claim(100+core.INTERVAL)
            store.failed(100,core.INTERVAL,"source_error",token=token)

    def test_stale_result_cannot_close_new_claim(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            first=store.claim(100)
            store.failed(100,core.INTERVAL,"source_error",token=first)
            second=store.claim(100+core.INTERVAL)
            with self.assertRaises(core.Denied):
                store.ingest([],100,token=first)
            self.assertEqual(store.status()["last_status"],"started")
            store.ingest([],100+core.INTERVAL,token=second)

    def test_legacy_claim_remains_held(self):
        with tempfile.TemporaryDirectory() as tmp:
            store=core.Store(Path(tmp)/"opportunities.sqlite")
            with store.db() as db:
                db.execute("UPDATE scan_state SET last_status='started'")
            with self.assertRaises(core.Denied):
                store.claim(10000)
