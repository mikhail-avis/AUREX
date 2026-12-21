"""Native CLI integration tests; all provider responses are local fixtures."""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

import httpx
from aurex.__main__ import main, THREAD_ID
from aurex.core import Store
from aurex.checkpoints import checkpointed_graph
from test_workflow import fixture, source

class CliTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.cp=self.root/"workflow.sqlite"
        self.config={"configurable":{"thread_id":THREAD_ID}}

    def invoke(self, command, transport=None):
        out=io.StringIO()
        with redirect_stdout(out):
            code=main([command],state_root=self.root,transport=transport)
        return code,json.loads(out.getvalue())

    def forbidden(self,request):
        self.fail("Unexpected provider request")

    def test_checkpoint_inspection_does_not_create_state(self):
        code,result=self.invoke("checkpoint",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,0)
        self.assertEqual(result["status"],"no_checkpoint")
        self.assertFalse(self.cp.exists())
        self.assertFalse((self.root/"opportunities.sqlite").exists())

    def test_scan_persists_and_readback_is_offline(self):
        code,result=self.invoke("scan",source([fixture()]))
        self.assertEqual(code,0)
        self.assertEqual(result["status"],"needs_evidence")
        self.assertTrue(self.cp.exists())
        code,restored=self.invoke("checkpoint",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,0)
        self.assertEqual(restored["status"],"completed")
        self.assertEqual(restored["workflow"]["status"],"needs_evidence")
        self.assertEqual(restored["workflow"]["leads"][0]["provider_id"],1)
        self.assertIsNone(restored["workflow"]["actual_profit_cents"])

    def test_rate_limit_on_subsequent_scan(self):
        self.assertEqual(self.invoke("scan",source([fixture()]))[0],0)
        code,result=self.invoke("scan",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,3)
        self.assertEqual(result["status"],"deferred")

    def test_incomplete_checkpoint_blocks_new_scan(self):
        store=Store(self.root/"opportunities.sqlite")
        with checkpointed_graph(self.cp,store,{}) as graph:
            graph.update_state(self.config,{"status":"acquired","leads":[]},as_node="acquire")
            self.assertTrue(graph.get_state(self.config).next)
        code,result=self.invoke("scan",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,2)
        self.assertEqual(result["status"],"recovery_required")
        code,result=self.invoke("checkpoint",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,0)
        self.assertEqual(result["status"],"incomplete")

    def test_missing_saver_fails_closed(self):
        from importlib.metadata import PackageNotFoundError
        with patch("aurex.checkpoints.version",side_effect=PackageNotFoundError("fixture")):
            code,result=self.invoke("scan",httpx.MockTransport(self.forbidden))
        self.assertEqual(code,2)
        self.assertEqual(result["status"],"blocked")
        self.assertFalse(self.cp.exists())

    def test_status_and_leads_do_not_create_checkpoint(self):
        for command in ("status","leads"):
            self.assertEqual(self.invoke(command,httpx.MockTransport(self.forbidden))[0],0)
        self.assertFalse(self.cp.exists())
