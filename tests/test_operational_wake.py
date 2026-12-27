"""Durable work selection in the existing bounded operational loop."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from aurex import capabilities, core
from aurex.controller import Registry
from aurex.engineering import Engineering
from aurex.experiments import Experiments
from aurex.venture_selection import OWNER, RESEARCH_CRITERION
from aurex.venture_loop import operate


class WakeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = core.Store(self.root / "opportunities.sqlite")
        self.registry = Registry(self.root / "hypotheses.sqlite")
        self.book = Experiments(self.registry)
        clock = patch("time.time", return_value=1000)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.row = self.book.reserve(self.registry.add("Discovery")["id"], OWNER,
                                     RESEARCH_CRITERION, attempts=2, seconds=2100)
        self.eid = self.row["id"]

    def drift(self):
        folder = self.root / "adapters"
        folder.mkdir()
        for name, _ in capabilities._SCAN.sources:
            data = Path(capabilities.__file__).with_name(name).read_bytes()
            if name == "research_operation.py":
                data = data.replace(b"\n", b"\r\n")
            (folder / name).write_bytes(data)
        scoped = patch.object(capabilities, "__file__", str(folder / "capabilities.py"))
        scoped.start()
        self.addCleanup(scoped.stop)

    def test_local_progress_does_not_stop_after_scope(self):
        self.drift()
        with patch("time.sleep") as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=5)
            self.assertEqual(Engineering(self.book).pending(self.eid)[0]["state"], "built")
            self.assertEqual(result["cycles"], 2)
            self.assertEqual(result["wake"]["reason"], "engineering_evidence")
            self.assertEqual(result["wake"]["experiment"], self.eid)
            sleep.assert_not_called()
            client.assert_not_called()

    def test_one_cycle_and_reopen_rebuild_wake(self):
        self.drift()
        first = operate(self.store, self.book, cycles=1)
        self.assertIn("wake", first)
        self.assertEqual(first["wake"]["reason"], "local_build")
        reopened = Experiments(self.registry)
        second = operate(self.store, reopened, cycles=1)
        self.assertEqual(second["wake"]["reason"], "engineering_evidence")
        before = reopened.history(self.eid)
        self.assertEqual(operate(self.store, reopened, cycles=1)["wake"], second["wake"])
        self.assertEqual(before, reopened.history(self.eid))

    def test_long_provider_cooldown_returns_without_polling(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 1200, "rate_limited", token=token)
        with patch("time.sleep") as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=3)
            self.assertEqual(result["cycles"], 1)
            self.assertEqual(result["wake"]["at"], 2200)
            self.assertEqual(result["wake"]["reason"], "research_due")
            sleep.assert_not_called()
            client.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)

    def test_cancel_during_sleep_never_dispatches(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 900, "rate_limited", token=token)
        def cancel(seconds):
            self.assertEqual(seconds, 900)
            self.clock.return_value += seconds
            self.book.cancel(self.eid, OWNER)
        with patch("time.sleep", side_effect=cancel) as sleep, patch.object(core.httpx, "Client") as client:
            result = operate(self.store, self.book, cycles=2, interval=900)
            self.assertEqual(result["last"]["status"], "held")
            sleep.assert_called_once()
            client.assert_not_called()

    def test_deferred_past_deadline_never_extends_reservation(self):
        token = self.store.claim(1000)
        self.store.failed(1000, 3000, "rate_limited", token=token)
        with patch("time.sleep") as sleep:
            result = operate(self.store, self.book, cycles=6, interval=900)
            self.assertEqual(result["wake"]["reason"], "expiry")
            self.assertEqual(result["wake"]["at"], self.row["deadline"])
            sleep.assert_not_called()
        self.assertEqual(self.book.recover()["attempt"], 0)

    def test_irreproducible_scope_cannot_busy_retry(self):
        self.drift()
        path = self.root / "adapters" / "research_operation.py"
        path.write_bytes(path.read_bytes() + b"# unknown change")
        with patch("time.sleep") as sleep:
            result = operate(self.store, self.book, cycles=60)
            self.assertEqual(result["cycles"], 2)
            self.assertEqual(result["wake"]["reason"], "engineering_evidence")
            sleep.assert_not_called()
        self.assertEqual(Engineering(self.book).pending(self.eid)[0]["state"], "scoped")


class DependencyWakeTests(unittest.TestCase):
    def test_ready_work_runs_while_dependent_advisory_waits_and_wakes_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from aurex.engineering_wake import enqueue_when_ready
        from aurex.inference.scheduler import QueueRejected, Scheduler
        from test_engineering import EngineeringTests

        setup = EngineeringTests()
        self.addCleanup(setup.doCleanups)
        setup.setUp()
        prerequisite = setup.file()["id"]
        dependent = setup.file(capability="fixture.waiting", dependencies=(prerequisite,))["id"]
        independent = setup.file(capability="fixture.independent")["id"]
        setup.build(prerequisite)
        scheduler = Scheduler(state_path=setup.reg.path.with_name("scheduler.sqlite"))
        observed_wait = Event()

        class ObservedEngineering(Engineering):
            def advisory(self, eid, rid):
                try:
                    return super().advisory(eid, rid)
                except core.Denied:
                    observed_wait.set()
                    raise

        worker = ObservedEngineering(Experiments(setup.reg))
        with patch("aurex.engineering._deployment", return_value="5"*64), ThreadPoolExecutor(1) as pool:
            waiting = pool.submit(enqueue_when_ready, worker, setup.eid, dependent, scheduler, 5)
            self.assertTrue(observed_wait.wait(2))
            self.assertTrue(enqueue_when_ready(worker, setup.eid, independent, scheduler, 0))
            ready = scheduler.take()
            self.assertEqual(ready.ident, independent)
            scheduler.complete(ready, 1, 0, 0)
            self.assertFalse(waiting.done())
            setup.queue.advance(setup.eid, prerequisite, "resolved", "5"*64)
            self.assertTrue(waiting.result(timeout=2))
            unblocked = scheduler.take()
            self.assertEqual(unblocked.ident, dependent)
            scheduler.complete(unblocked, 1, 0, 0)
            with self.assertRaises(QueueRejected):
                enqueue_when_ready(worker, setup.eid, dependent, scheduler, 0)
            self.assertIsNone(scheduler.take())

    def test_blocked_request_without_wait_never_enqueues(self):
        from aurex.engineering_wake import enqueue_when_ready
        from aurex.inference.scheduler import Scheduler

        w = WakeTests()
        self.addCleanup(w.doCleanups)
        w.setUp()
        q = Engineering(w.book)
        args = dict(operation="scan", requirements="Offline", criteria="Journal", evidence="a"*64)
        dep = q.submit(w.eid, OWNER, capability="fixture.held", **args)
        item = q.submit(w.eid, OWNER, capability="fixture.waiting", dependencies=(dep["id"],), **args)
        scheduler = Scheduler()
        self.assertFalse(enqueue_when_ready(q, w.eid, item["id"], scheduler, 0))
        self.assertIsNone(scheduler.take())


class NexusAdvisoryWorkerTests(unittest.TestCase):
    def test_revoked_advisory_is_rejected_before_the_model_sees_it(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from aurex.inference.admission import Calibration
        from aurex.inference.recovery import Journal
        from aurex.inference.scheduler import QueueRejected
        from aurex.nexus_advisory_worker import NexusAdvisoryWorker
        from test_engineering import EngineeringTests
        from test_inference_broker import OwnerFixture, BackendFixture

        setup = EngineeringTests()
        self.addCleanup(setup.doCleanups)
        setup.setUp()
        dep = setup.file()["id"]
        target = setup.file(capability="fixture.waiting", dependencies=(dep,))["id"]
        independent = setup.file(capability="fixture.ready")["id"]
        setup.build(dep)
        wait_started = Event()

        class ObservedEngineering(Engineering):
            def advisory(self, eid, rid):
                try:
                    return super().advisory(eid, rid)
                except core.Denied:
                    if rid == target:
                        wait_started.set()
                    raise

        engineering = ObservedEngineering(Experiments(setup.reg))
        backend = BackendFixture()
        journal = Journal(setup.reg.path.with_name("advisory-journal.sqlite"))
        worker = NexusAdvisoryWorker(engineering, setup.eid, OwnerFixture(), backend, journal)
        worker.set_calibration(Calibration(worker.runtime_identity(), 4096, 1))
        grants = {"fixture.ready", "fixture.waiting"}
        with patch.object(core, "authorize", side_effect=lambda name: name in grants), \
             patch.object(engineering, "get", wraps=engineering.get), \
             patch("aurex.engineering._deployment", return_value="5"*64), \
             patch.object(backend, "count", wraps=backend.count) as tokenized, ThreadPoolExecutor(1) as pool:
            pending = pool.submit(worker.offer, target, 5)
            self.assertTrue(wait_started.wait(2))
            self.assertTrue(worker.offer(independent, 0))
            self.assertEqual(worker.run_next().status, "completed")
            setup.queue.advance(setup.eid, dep, "resolved", "5"*64)
            self.assertTrue(pending.result(timeout=2))
            grants.remove("fixture.waiting")
            result = worker.run_next()
            self.assertEqual((result.ident, result.status), (target, "rejected"))
            self.assertEqual(backend.calls, 1)
            tokenized.assert_called_once()
            self.assertEqual(journal.state()["phase"], "ready")
            with self.assertRaises(QueueRejected):
                worker.offer(target, 0)
            self.assertIsNone(worker.run_next())

    def test_broker_rechecks_gate_after_token_count(self):
        from aurex.inference.admission import Calibration
        from aurex.inference.recovery import Journal
        from aurex.nexus_advisory_worker import NexusAdvisoryWorker
        from test_engineering import EngineeringTests
        from test_inference_broker import OwnerFixture, BackendFixture

        setup = EngineeringTests()
        self.addCleanup(setup.doCleanups)
        setup.setUp()
        rid = setup.file()["id"]
        backend = BackendFixture()
        worker = NexusAdvisoryWorker(setup.queue, setup.eid, OwnerFixture(), backend,
                                      Journal(setup.reg.path.with_name("advisory-journal.sqlite")))
        worker.set_calibration(Calibration(worker.runtime_identity(), 4096, 1))
        allowed = True
        def count(_prompt):
            nonlocal allowed
            allowed = False
            return 10
        with patch.object(core, "authorize", side_effect=lambda _: allowed), patch.object(backend, "count", side_effect=count):
            self.assertTrue(worker.offer(rid, 0))
            self.assertEqual(worker.run_next().status, "rejected")
        self.assertEqual(backend.calls, 0)

    def test_offer_waits_for_permission_without_consuming_identity(self):
        from test_engineering import EngineeringTests
        from test_inference_broker import OwnerFixture, BackendFixture
        from aurex.inference.recovery import Journal
        from aurex.nexus_advisory_worker import NexusAdvisoryWorker

        fx = EngineeringTests()
        self.addCleanup(fx.doCleanups)
        fx.setUp()
        rid = fx.file()['id']
        fixture = NexusAdvisoryWorker(
            fx.queue, fx.eid, OwnerFixture(), BackendFixture(),
            Journal(fx.reg.path.with_name('qualification.sqlite')),
        )
        with patch.object(core,'authorize',side_effect=core.Denied('Not granted yet')):
            self.assertFalse(fixture.offer(rid, 0), 'An ungranted request was admitted to the advisory queue')
        with patch.object(core,'authorize',return_value=True):
            self.assertTrue(fixture.offer(rid, 0), 'Newly granted request did not retain its admission slot')
