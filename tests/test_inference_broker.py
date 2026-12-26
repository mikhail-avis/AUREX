import tempfile
import unittest
from pathlib import Path
from aurex.inference.admission import Calibration
from aurex.inference.broker import Broker
from aurex.inference.kobold import Perf, BackendError
from aurex.inference.recovery import Journal
from aurex.inference.scheduler import Request

class OwnerFixture:
    session="fixture-session"
    def verify(self): return None

class BackendFixture:
    def __init__(self): self.calls=0;self.fail=False;self.busy=False;self.actual=10
    def identity(self): return ("koboldcpp/Ornith-1.5-9B-Q4_K_M","fixture")
    def context(self): return 4096
    def count(self,prompt): return 10
    def perf(self): return Perf(not self.busy,0,self.calls,self.actual,2)
    def generate(self,prompt,context,output,key):
        self.calls+=1
        if self.fail: raise BackendError("ambiguous timeout")
        return "fixture response"

class BrokerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.j=Journal(Path(tmp.name)/"journal.sqlite")
        self.k=BackendFixture();self.o=OwnerFixture()
        self.b=Broker(self.o,self.k,self.j,qualification_only=True)
        self.b.set_calibration(Calibration(self.b.runtime_identity(),4096,1))
    def add(self,ident="a"):
        self.b.submit(Request(ident,"venture","fixture prompt",16))

    def test_sequential_native_usage(self):
        self.add();self.add("b")
        first=self.b.run_next();second=self.b.run_next()
        self.assertEqual([first.status,second.status],["completed","completed"])
        self.assertEqual(self.k.calls,2)
        self.assertEqual(self.j.state()["phase"],"ready")
        self.assertEqual(first.input_tokens,10)
        self.assertTrue(first.qualification_only)

    def test_timeout_quarantines_next_request(self):
        self.k.fail=True;self.add();self.add("b")
        self.assertEqual(self.b.run_next().status,"quarantined")
        self.assertEqual(self.j.state()["phase"],"quarantined")
        self.assertIsNone(self.b.run_next())
        self.assertEqual(self.k.calls,1)

    def test_busy_refuses_generation(self):
        self.k.busy=True;self.add()
        self.assertEqual(self.b.run_next().status,"quarantined")
        self.assertEqual(self.k.calls,0)

    def test_native_overhead_drift_quarantined(self):
        self.k.actual=15;self.add()
        self.assertEqual(self.b.run_next().status,"quarantined")
        self.assertEqual(self.k.calls,1)

    def test_missing_calibration_rejects(self):
        b=Broker(self.o,self.k,self.j,qualification_only=True)
        b.submit(Request("c","nexus","fixture",8))
        self.assertEqual(b.run_next().status,"rejected")
        self.assertEqual(self.k.calls,0)

    def test_recovery_requires_fresh_calibration(self):
        self.k.fail=True;self.add()
        self.assertEqual(self.b.run_next().status,"quarantined")
        self.k.fail=False
        self.b.recover()
        self.assertEqual(self.j.state()["phase"],"ready")
        self.add("b")
        self.assertEqual(self.b.run_next().status,"rejected")
        self.assertEqual(self.k.calls,1)

    def test_no_production_activation(self):
        from aurex.inference.ownership import OwnershipError
        with self.assertRaises(OwnershipError):
            Broker(self.o,self.k,self.j,qualification_only=False)

    def test_lower_token_count_drift_quarantines(self):
        self.k.actual=5;self.add()
        self.assertEqual(self.b.run_next().status,"quarantined")

    def test_two_workers_cannot_overlap(self):
        import threading
        started=threading.Event()
        release=threading.Event()
        original=self.k.generate
        def paused(*args):
            started.set()
            if not release.wait(2): raise BackendError("fixture wait expired")
            return original(*args)
        self.k.generate=paused
        self.add();self.add("b")
        results=[]
        t=threading.Thread(target=lambda:results.append(self.b.run_next()))
        t.start()
        try:
            self.assertTrue(started.wait(2))
            self.assertIsNone(self.b.run_next())
        finally:
            release.set();t.join(3)
        self.assertFalse(t.is_alive())
        self.assertEqual(results[0].status,"completed")
        self.assertEqual(self.b.run_next().status,"completed")
        self.assertEqual(self.k.calls,2)

    def test_completion_failure_holds_broker_after_generation(self):
        from unittest.mock import patch
        from aurex.inference.scheduler import QueueRejected

        self.add()
        self.add("b")
        with patch.object(self.b.scheduler, "complete", side_effect=QueueRejected("write failed")):
            with self.assertRaisesRegex(QueueRejected, "write failed"):
                self.b.run_next()

        self.assertEqual(self.k.calls, 1)
        self.assertIsNone(self.b.calibration)
        self.assertIsNone(self.b.run_next())
        self.assertEqual(self.k.calls, 1)
        self.assertEqual(self.b.scheduler.metrics()["venture"]["queued"], 1)
        self.assertEqual(self.b.scheduler.metrics()["venture"]["completed"], 0)

    def test_persistent_completion_precedes_journal_ready_at_crash(self):
        import os
        import subprocess
        import sys
        from aurex.inference.scheduler import QueueRejected, Scheduler

        root=self.j.path.parent
        child=r"""
import os, sys
from pathlib import Path
from test_inference_broker import BackendFixture, OwnerFixture
from aurex.inference.admission import Calibration
from aurex.inference.broker import Broker
from aurex.inference.recovery import Journal
from aurex.inference.scheduler import Request, Scheduler

class CrashAfterFinish(Journal):
    def finish(self,*args):
        super().finish(*args)
        os._exit(73)

root=Path(sys.argv[1])
broker=Broker(OwnerFixture(),BackendFixture(),CrashAfterFinish(root/"journal.sqlite"),
              scheduler=Scheduler(state_path=root/"scheduler.sqlite"))
broker.set_calibration(Calibration(broker.runtime_identity(),4096,1))
broker.submit(Request("first","venture","fixture",16))
broker.submit(Request("next","venture","fixture",16))
broker.run_next()
"""
        tests=Path(__file__).resolve().parent
        import_paths=[str(tests),str(tests.parent/"src")]
        code="import sys;sys.path[:0]="+repr(import_paths)+";"+child
        p=subprocess.run([sys.executable,"-B","-c",code,str(root)],timeout=20)
        self.assertEqual(p.returncode,73)
        self.assertEqual(self.j.state()["phase"],"ready")
        scheduler=Scheduler(state_path=root/"scheduler.sqlite")
        first=scheduler.metrics()["venture"]
        self.assertEqual((first["completed"],first["input_tokens"],first["output_tokens"],first["queued"]),(1,10,2,1))
        with self.assertRaises(QueueRejected):
            scheduler.put(Request("first","venture","fixture",16))
        backend=BackendFixture()
        resumed=Broker(self.o,backend,self.j,scheduler=scheduler)
        resumed.set_calibration(Calibration(resumed.runtime_identity(),4096,1))
        self.assertEqual(resumed.run_next().ident,"next")
        self.assertEqual(backend.calls,1)
        final=Scheduler(state_path=root/"scheduler.sqlite").metrics()["venture"]
        self.assertEqual((final["completed"],final["input_tokens"],final["output_tokens"],final["queued"]),(2,20,4,0))

    def test_journal_finish_failure_keeps_completed_job_out_of_replay(self):
        from unittest.mock import patch
        from aurex.inference.recovery import Quarantined
        from aurex.inference.scheduler import QueueRejected, Scheduler

        path=self.j.path.with_name("persistent-scheduler.sqlite")
        self.b.scheduler=Scheduler(state_path=path)
        self.add()
        self.add("b")
        with patch.object(self.j,"finish",side_effect=Quarantined("finish failed")):
            with self.assertRaisesRegex(Quarantined,"finish failed"):
                self.b.run_next()
        self.assertEqual(self.j.state()["phase"],"inflight")
        self.assertIsNone(self.b.run_next())
        reopened=Scheduler(state_path=path)
        self.assertEqual(reopened.metrics()["venture"]["completed"],1)
        with self.assertRaises(QueueRejected):
            reopened.put(Request("a","venture","fixture prompt",16))
        self.b.recover()
        self.b.set_calibration(Calibration(self.b.runtime_identity(),4096,1))
        self.assertEqual(self.b.run_next().ident,"b")
        self.assertEqual(self.k.calls,2)
        self.assertEqual(reopened.metrics()["venture"]["input_tokens"],20)
