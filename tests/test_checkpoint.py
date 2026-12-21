"""Test-first qualification of the real LangGraph SQLite saver."""
import sqlite3
import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from aurex.core import Store, Denied
from aurex.checkpoints import checkpointed_graph
from test_workflow import fixture, source

class CheckpointTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.store=Store(self.root/"scan.sqlite")
        self.cp=self.root/"graph.sqlite"
        self.config={"configurable":{"thread_id":str(uuid4())}}

    def test_reopen_without_reexecuting_completed_scan(self):
        with checkpointed_graph(self.cp,self.store,{},transport=source([fixture()]),now=1000) as graph:
            graph.invoke({},self.config)
        def unexpected(request):
            self.fail("Reading checkpoint contacted provider")
        import httpx
        with checkpointed_graph(self.cp,Store(self.store.path),{},
                transport=httpx.MockTransport(unexpected),now=1001) as graph:
            restored=graph.get_state(self.config)
            self.assertEqual(restored.values["status"],"needs_evidence")
            self.assertEqual(restored.values["leads"][0]["provider_id"],1)
            self.assertEqual(restored.next,())
            self.assertIsNone(restored.values["actual_profit_cents"])
            # Even an explicit new scan cannot bypass persistent rate limiting.
            self.assertEqual(graph.invoke({},self.config)["status"],"deferred")
        self.assertEqual(Store(self.store.path).status()["lead_count"],1)

    def test_foreign_database_refused_without_change(self):
        foreign=self.root/"foreign.sqlite"
        conn=sqlite3.connect(foreign)
        try:
            conn.execute("CREATE TABLE foreign_data(id integer)")
            conn.commit()
        finally:
            conn.close()
        before=foreign.read_bytes()
        with self.assertRaises(Denied):
            with checkpointed_graph(foreign,self.store,{}):
                self.fail("Foreign checkpoint opened")
        self.assertEqual(before,foreign.read_bytes())

    def test_scanner_database_cannot_be_checkpoint(self):
        before=self.store.path.read_bytes()
        with self.assertRaises(Denied):
            with checkpointed_graph(self.store.path,self.store,{}):
                self.fail("Scanner database opened as checkpoint")
        self.assertEqual(before,self.store.path.read_bytes())

    def test_checkpoint_cannot_be_rebound_to_other_scanner(self):
        with checkpointed_graph(self.cp,self.store,{},transport=source([fixture()]),now=1000) as graph:
            graph.invoke({},self.config)
        other=Store(self.root/"other.sqlite")
        with self.assertRaises(Denied):
            with checkpointed_graph(self.cp,other,{}):
                self.fail("Checkpoint bound to foreign scanner")
        self.assertEqual(other.status()["lead_count"],0)

    def test_empty_existing_file_denied(self):
        self.cp.touch()
        with self.assertRaises(Denied):
            with checkpointed_graph(self.cp,self.store,{}):
                self.fail("Unowned empty file accepted")
        self.assertEqual(self.cp.read_bytes(),b"")

    def test_thread_isolation(self):
        with checkpointed_graph(self.cp,self.store,{},transport=source([fixture()]),now=1000) as graph:
            graph.invoke({},self.config)
            unused={"configurable":{"thread_id":str(uuid4())}}
            self.assertEqual(graph.get_state(unused).values,{})
