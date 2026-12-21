import unittest
from aurex.inference.scheduler import Scheduler, Request, QueueRejected

class SchedulerTests(unittest.TestCase):
    def test_weighted_measured_service(self):
        s=Scheduler(capacity=150)
        for i in range(100):
            s.put(Request("n"+str(i),"nexus","fixture",8)) if i<50 else None
            s.put(Request("v"+str(i),"venture","fixture",8))
        for i in range(100):
            r=s.take()
            s.complete(r,1_000_000,10,8)
        self.assertEqual(s.metrics()["nexus"]["completed"],35)
        self.assertEqual(s.metrics()["venture"]["completed"],65)

    def test_work_conserving_no_idle_debt(self):
        s=Scheduler()
        for i in range(10):
            s.put(Request("n"+str(i),"nexus","fixture",8))
            r=s.take();s.complete(r,100,1,1)
        s.put(Request("v","venture","fixture",8))
        self.assertEqual(s.take().swarm,"venture")

    def test_critical_priority_bounded(self):
        s=Scheduler()
        for i in range(4): s.put(Request("n"+str(i),"nexus","fixture",8,critical=True))
        s.put(Request("v","venture","fixture",8))
        sequence=[]
        for _ in range(3):
            r=s.take();sequence.append(r.swarm);s.complete(r,100,1,1)
        self.assertEqual(sequence,["nexus","nexus","venture"])

    def test_bounds_and_duplicate(self):
        s=Scheduler(capacity=1)
        r=Request("a","nexus","fixture",8)
        s.put(r)
        with self.assertRaises(QueueRejected): s.put(r)
        with self.assertRaises(QueueRejected): s.put(Request("b","venture","fixture",8))
        with self.assertRaises(QueueRejected): Request("c","venture","fixture",8,critical=True)
        self.assertEqual(s.take(),r)
        with self.assertRaises(QueueRejected): s.take()

    def test_critical_work_cannot_starve_normal_nexus(self):
        s=Scheduler()
        s.put(Request("normal","nexus","fixture",8))
        for i in range(5): s.put(Request("urgent"+str(i),"nexus","fixture",8,True))
        order=[]
        for _ in range(3):
            r=s.take();order.append(r.ident);s.complete(r,10,1,1)
        self.assertEqual(order[-1],"normal")
