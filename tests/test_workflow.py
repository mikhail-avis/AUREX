"""Offline contract tests; no external network, inference or commercial writes."""
import json
import tempfile
import unittest
from pathlib import Path
import httpx
from aurex.core import Store, Denied
from aurex.workflow import build_graph
from aurex.review import QualificationReviewer

def fixture(i=1, title="AUD 50 bounty"):
    return {"id":i,"number":i,"html_url":f"https://github.com/example/project/issues/{i}",
            "title":title,"state":"open","labels":[{"name":"bounty"}],
            "user":{"login":"do-not-store"}}

def source(items, status=200):
    def handler(request):
        assert request.method=="GET"
        assert request.url.host=="api.github.com"
        return httpx.Response(status,stream=httpx.ByteStream(json.dumps(
            {"items":items,"incomplete_results":False}).encode()))
    return httpx.MockTransport(handler)

def scenario(**patch):
    return dict(dict(fee_cents=500,upfront_cents=0,other_cost_cents=0,
        probability_bps=5000,minutes=30,capability_available=True),**patch)

class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path=Path(self.tmp.name)/"state.sqlite"
        self.store=Store(self.path)

    def test_deterministic_scan_and_valuation(self):
        graph=build_graph(self.store,{1:scenario()},transport=source([fixture()]),now=1000)
        result=graph.invoke({})
        self.assertEqual(result["status"],"review_unavailable")
        self.assertEqual(result["valuations"][0]["expected_net_cents"],2250)
        self.assertFalse(result["valuations"][0]["executable"])
        self.assertIsNone(result["actual_profit_cents"])
        self.assertEqual(Store(self.path).status()["lead_count"],1)
        self.assertNotIn("do-not-store",self.path.read_bytes().decode("latin1"))

    def test_rate_limit_survives_restart(self):
        build_graph(self.store,{},transport=source([fixture()]),now=1000).invoke({})
        result=build_graph(Store(self.path),{},transport=source([]),now=1001).invoke({})
        self.assertEqual(result["status"],"deferred")
        self.assertEqual(result["valuations"],[])

    def test_missing_assumptions_not_invented(self):
        result=build_graph(self.store,{},transport=source([fixture()]),now=1000).invoke({})
        self.assertEqual(result["status"],"needs_evidence")
        self.assertEqual(result["valuations"],[])

    def test_upfront_cost_rejects_review(self):
        result=build_graph(self.store,{1:scenario(upfront_cents=1)},
            transport=source([fixture()]),now=1000).invoke({})
        self.assertEqual(result["status"],"no_eligible_scenario")

    def test_source_failure(self):
        result=build_graph(self.store,{},transport=source([],500),now=1000).invoke({})
        self.assertEqual(result["status"],"source_error")
        self.assertEqual(self.store.status()["last_status"],"source_error")

    def test_crewai_real_framework_qualification(self):
        calls=[]
        def answer(messages):
            calls.append(messages)
            return 'Final Answer: {"decision":"investigate","reason_code":"verify_terms"}'
        result=build_graph(self.store,{1:scenario()},transport=source([fixture()]),
            now=1000,reviewer=QualificationReviewer(answer)).invoke({})
        self.assertEqual(result["status"],"qualification_reviewed")
        self.assertEqual(result["review"]["decision"],"investigate")
        self.assertTrue(result["review"]["qualification_only"])
        self.assertGreaterEqual(len(calls),1)
        self.assertLessEqual(len(calls),2)
        self.assertIsNone(result["actual_profit_cents"])

    def test_crewai_invalid_output_fails_closed(self):
        result=build_graph(self.store,{1:scenario()},transport=source([fixture()]),
            now=1000,reviewer=QualificationReviewer(lambda _: "Final Answer: buy now")).invoke({})
        self.assertEqual(result["status"],"review_rejected")
        self.assertIsNone(result["review"])

    def test_crewai_import_error_fails_closed(self):
        from unittest.mock import patch
        with patch("aurex.review._load_crewai",side_effect=OSError("fixture unavailable")):
            result=build_graph(self.store,{1:scenario()},transport=source([fixture()]),
                now=1000,reviewer=QualificationReviewer(lambda _: "unused")).invoke({})
        self.assertEqual(result["status"],"review_rejected")
        self.assertIsNone(result["review"])
        self.assertIsNone(result["actual_profit_cents"])

    def test_crewai_qualification_storage_is_private_and_opted_out(self):
        import os
        import appdirs
        from aurex.review import _load_crewai
        _load_crewai()
        from crewai_core import paths, user_data
        root=Path(paths.db_storage_path()).resolve()
        self.assertTrue(root.is_relative_to(Path(tempfile.gettempdir()).resolve()))
        self.assertTrue(root.name.startswith("aurex-crewai-"))
        self.assertIsNot(paths.appdirs,appdirs)
        self.assertEqual(os.environ["CREWAI_TRACING_ENABLED"],"false")
        consent=json.loads((root/".crewai_user.json").read_text(encoding="utf-8"))
        self.assertIs(consent["trace_consent"],False)
        self.assertTrue(user_data.has_user_declined_tracing())

    def test_native_graph_checkpoint(self):
        from langgraph.checkpoint.memory import InMemorySaver
        graph=build_graph(self.store,{},transport=source([fixture()]),now=1000,
            checkpointer=InMemorySaver())
        config={"configurable":{"thread_id":"offline-qualification"}}
        graph.invoke({},config)
        self.assertEqual(graph.get_state(config).values["status"],"needs_evidence")

if __name__=="__main__":
    unittest.main()
