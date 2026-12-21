import unittest
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from aurex.core import Store, parse_leads
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex.venture_selection import submit_next

class VentureSelectionTests(unittest.TestCase):
    def test_reservation_recovery_and_no_duplicate(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            leads=parse_leads({"incomplete_results":False,"items":[{"id":1,"number":1,"state":"open","html_url":"https://github.com/example/project/issues/1","title":"AUD 100","labels":[{"name":"bounty"}]}]})
            now=int(time.time())
            store.ingest(leads,now,token=store.claim(now))
            first=submit_next(store,book)
            self.assertEqual(first["status"],"reserved")
            self.assertFalse(first["execution_started"])
            self.assertEqual(first["experiment"]["attempt"],0)
            again=submit_next(store,book)
            self.assertEqual(again["experiment"]["id"],first["experiment"]["id"])
            book.cancel(first["experiment"]["id"],"venture-selection")
            self.assertEqual(submit_next(store,book)["status"],"no_candidate")
    def test_empty_store(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(submit_next(Store(root/"opportunities.sqlite"),Experiments(Registry(root/"hypotheses.sqlite")))["status"],"no_candidate")

    def test_cli_cycle(self):
        import io
        import json
        from contextlib import redirect_stdout
        from aurex.__main__ import main
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            now=int(time.time())
            store.ingest(parse_leads({"incomplete_results":False,"items":[{"id":2,"number":2,"state":"open","html_url":"https://github.com/example/project/issues/2","title":"AUD 200","labels":[{"name":"bounty"}]}]}),now,token=store.claim(now))
            def invoke():
                output=io.StringIO()
                with redirect_stdout(output):
                    self.assertEqual(main(["venture-cycle"],state_root=root),0)
                return json.loads(output.getvalue())
            first=invoke()
            self.assertEqual(first["status"],"reserved")
            self.assertFalse(first["execution_started"])
            second=invoke()
            self.assertEqual(second["status"],"active")
            self.assertEqual(first["experiment"]["id"],second["experiment"]["id"])
            self.assertFalse(second["execution_started"])

    def test_unknown_reward_is_selectable(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            now=int(time.time())
            store.ingest(parse_leads({"incomplete_results":False,"items":[{"id":3,"number":3,"state":"open","html_url":"https://github.com/example/project/issues/3","title":"Help wanted","labels":[{"name":"bounty"}]}]}),now,token=store.claim(now))
            self.assertEqual(submit_next(store,book)["status"],"reserved")

    def test_selected_unknown_reward_dispatches_after_cooldown(self):
        from unittest.mock import patch
        from aurex.venture_loop import operational_step
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            now=int(time.time())
            leads=parse_leads({"incomplete_results":False,"items":[{"id":4,"number":4,"state":"open","html_url":"https://github.com/example/project/issues/4","title":"Help wanted","labels":[{"name":"bounty"}]}]})
            store.ingest(leads,now,token=store.claim(now))
            with patch("aurex.capabilities.healthy",return_value=True):
                first=operational_step(store,book)
                self.assertEqual(first["status"],"selection")
                row=first["selection"]["experiment"]
                self.assertGreater(row["deadline"],now+960)
                self.assertEqual(operational_step(store,book)["status"],"advisory_wait")
                with store.db() as db:
                    db.execute("UPDATE scan_state SET next_at=0")
                receipt=dict(new_leads=0,observed_leads=0,classification="unverified_leads",actual_profit_cents=None)
                with patch("aurex.core.scan",return_value=receipt) as scan:
                    result=operational_step(store,book)
                self.assertEqual(result["status"],"research_returned")
                self.assertEqual(result["experiment"]["state"],"completed")
                scan.assert_called_once()
            self.assertEqual(book.history(row["id"])[-1]["state"],"completed")
