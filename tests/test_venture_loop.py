import unittest
from dataclasses import replace
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest.mock import patch
from aurex.core import Store
from aurex.controller import Registry
from aurex.experiments import Experiments
from aurex import core, research_operation, specialist_profiles
from aurex.venture_loop import _checkpoint, operational_step, run
from aurex.venture_selection import OWNER, RESEARCH_CRITERION

class LoopTests(unittest.TestCase):
    def test_bounded_and_waits(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            with patch("aurex.venture_loop.time.sleep") as sleep:
                result=run(store,book,cycles=3,interval=60)
            self.assertEqual(result["cycles"],3)
            self.assertEqual(sleep.call_count,2)
            self.assertFalse(result["execution_started"])
    def test_bounds(self):
        with self.assertRaises(ValueError): run(None,None,cycles=0)
        with self.assertRaises(ValueError): run(None,None,interval=0)
    def test_recovery_holds_foreign_reservation(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Existing task")["id"],"other","Review")
            result=run(store,book,cycles=2)
            self.assertEqual(result["cycles"],1)
            self.assertEqual(result["last"]["experiment"]["id"],row["id"])
            self.assertEqual(result["status"],"held")

    def test_operational_discovery(self):
        from aurex.venture_loop import operational_step
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)

    def test_interrupted_discovery_holds(self):
        from aurex.venture_loop import operational_step
        import time
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            book=Experiments(Registry(root/"hypotheses.sqlite"))
            store.claim(int(time.time()))
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan") as scan:
                self.assertEqual(operational_step(store,book)["status"],"recovery_required")
                scan.assert_not_called()

    def test_reward_advisory_does_not_block_discovery(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER, CRITERION
        from aurex.engineering import Engineering
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Reward research")["id"],OWNER,CRITERION)
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)
            self.assertEqual(Engineering(book).pending(row["id"]),[])
            self.assertIsNone(book.recover())
            self.assertEqual(book.history(row["id"])[-1]["outcome"],"reward_advisory_retired")

    def test_legacy_reward_hold_does_not_block_discovery(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER, CRITERION
        from aurex.engineering import Engineering
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Reward research")["id"],OWNER,CRITERION)
            request=Engineering(book).submit(row["id"],OWNER,capability="research.github_reward",operation="verify",requirements="Reward review",criteria="Review",evidence="a"*64)
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value={"observed_leads":0}) as scan:
                self.assertEqual(operational_step(store,book)["status"],"discovered")
                scan.assert_called_once_with(store)
            self.assertEqual(Engineering(book).get(row["id"],request["id"])["state"],"queued")
            self.assertIsNone(book.recover())
            self.assertEqual(book.history(row["id"])[-1]["state"],"cancelled")

    def test_typed_dispatch_and_durable_return(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Authorized discovery")["id"],OWNER,"Collect public leads")
            receipt=dict(new_leads=0,observed_leads=0,classification="unverified_leads",actual_profit_cents=None)
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",return_value=receipt) as scan:
                result=operational_step(store,book)
                self.assertEqual(result["status"],"research_returned")
                self.assertEqual(result["experiment"]["state"],"completed")
                scan.assert_called_once()
            self.assertIsNone(book.recover())
            self.assertEqual([e["state"] for e in book.history(row["id"])],["reserved","running","completed"])

    def test_typed_uncertain_return_reconciles_without_replay(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Interrupted discovery")["id"],OWNER,"Collect public leads")
            with patch("aurex.capabilities.healthy",return_value=True), patch("aurex.core.scan",side_effect=RuntimeError("interrupted")) as scan:
                first=operational_step(store,book)
                self.assertEqual(first["experiment"]["state"],"quarantined")
                second=operational_step(store,book)
                self.assertEqual(second["status"],"reconciled")
                self.assertEqual(second["experiment"]["state"],"failed")
                scan.assert_called_once()
            self.assertIsNone(book.recover())
            self.assertEqual(book.history(row["id"])[-1]["outcome"],"reconciled")

    def test_unreturned_attempt_remains_held(self):
        from aurex.venture_loop import operational_step
        from aurex.venture_selection import OWNER
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            store=Store(root/"opportunities.sqlite")
            registry=Registry(root/"hypotheses.sqlite")
            book=Experiments(registry)
            row=book.reserve(registry.add("Unreturned discovery")["id"],OWNER,"Collect public leads")
            book._start(row["id"],OWNER,1)
            book.cancel(row["id"],OWNER)
            with patch("aurex.core.scan") as scan:
                self.assertEqual(operational_step(store,book)["status"],"held")
                scan.assert_not_called()
            self.assertEqual(book.recover()["state"],"quarantined")


class SupervisorHandoffTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.store = core.Store(root / "opportunities.sqlite")
        registry = Registry(root / "hypotheses.sqlite")
        self.book = Experiments(registry)
        self.row = self.book.reserve(registry.add("Investigate a public lead")["id"],
                                     OWNER, RESEARCH_CRITERION)
        self.scope = (research_operation.PERMISSION,)
        self.expected = _checkpoint(self.row)

    def step(self, *, scope=None, expected=None):
        return operational_step(self.store, self.book,
                                expected=self.expected if expected is None else expected,
                                valuer_scope=self.scope if scope is None else scope)

    def assert_untouched(self):
        self.assertEqual([e["state"] for e in self.book.history(self.row["id"])], ["reserved"])
        self.assertEqual(_checkpoint(self.book.recover()), self.expected)

    def test_actual_valuer_cannot_dispatch_and_does_not_fall_back(self):
        with patch.object(research_operation, "execute") as execute, patch.object(core, "scan") as scan:
            self.assertEqual(self.step()["status"], "held")
            execute.assert_not_called()
            scan.assert_not_called()
        self.assert_untouched()

    def test_stale_or_missing_checkpoint_never_calls_tool(self):
        stale = dict(self.expected, attempt=self.expected["attempt"] + 1)
        with patch.object(research_operation, "execute") as execute, patch.object(core, "scan") as scan:
            self.assertEqual(self.step(expected=stale)["status"], "held")
            result = operational_step(self.store, self.book, valuer_scope=self.scope)
            self.assertEqual(result["status"], "held")
            execute.assert_not_called()
            scan.assert_not_called()
        self.assert_untouched()

    def test_revocation_after_readiness_blocks_dispatch(self):
        # A synthetic permissive ceiling exercises the current-grant veto.
        role = replace(specialist_profiles.profile("venture.valuer", 1), action_ceiling=self.scope)
        grant = {research_operation.PERMISSION}
        def revoke(_spec):
            grant.clear()
            return True
        with patch.object(specialist_profiles, "profile", return_value=role), \
             patch("aurex.capabilities.healthy", side_effect=revoke) as ready, \
             patch.object(core, "authorize", side_effect=lambda name: name in grant), \
             patch.object(research_operation, "execute") as execute, patch.object(core, "scan") as scan:
            self.assertEqual(self.step()["status"], "held")
            ready.assert_called_once()
            execute.assert_not_called()
            scan.assert_not_called()
        self.assert_untouched()

    def test_empty_and_malformed_scope_never_call_tool(self):
        role = replace(specialist_profiles.profile("venture.valuer", 1), action_ceiling=self.scope)
        with patch.object(specialist_profiles, "profile", return_value=role), \
             patch("aurex.capabilities.healthy", return_value=True), \
             patch.object(core, "authorize", return_value=True), \
             patch.object(research_operation, "execute") as execute, patch.object(core, "scan") as scan:
            for scope in ((), ("publish",), list(self.scope)):
                with self.subTest(scope=scope):
                    self.assertEqual(self.step(scope=scope)["status"], "held")
            execute.assert_not_called()
            scan.assert_not_called()
        self.assert_untouched()

    def test_allowed_fixture_uses_existing_typed_adapter_once(self):
        # No real profile or capability is changed. The scanner is offline.
        role = replace(specialist_profiles.profile("venture.valuer", 1), action_ceiling=self.scope)
        receipt = dict(new_leads=0, observed_leads=0, classification="unverified_leads",
                       actual_profit_cents=None)
        with patch.object(specialist_profiles, "profile", return_value=role), \
             patch("aurex.capabilities.healthy", return_value=True), \
             patch.object(core, "authorize", return_value=True), \
             patch.object(core, "scan", return_value=receipt) as scan:
            self.assertEqual(self.step()["status"], "research_returned")
            self.assertEqual(self.step()["status"], "held")
            scan.assert_called_once()
        self.assertEqual([e["state"] for e in self.book.history(self.row["id"])],
                         ["reserved", "running", "completed"])
