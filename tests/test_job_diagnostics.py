"""Read-only diagnostic contracts; no native process launch."""
import sys
import unittest
from unittest.mock import Mock, patch
from aurex.job_diagnostics import ProcessIdList, decode_pid_list, native_pid_snapshot, rejected_ids, capture
from aurex.inference.ownership import WindowsOwner, OwnershipError

class JobDiagnosticTests(unittest.TestCase):
    def test_native_pid_counts_are_distinct(self):
        b=ProcessIdList()
        b.assigned=4;b.listed=3;b.pids[:4]=[100,101,102,999]
        self.assertEqual(decode_pid_list(b),{"assigned":4,"listed":3,"pids":[100,101,102],"complete":False})
        b.assigned=3
        self.assertTrue(decode_pid_list(b)["complete"])

    def test_invalid_pid_counts_and_identifiers_rejected(self):
        b=ProcessIdList()
        b.assigned=1;b.listed=2
        with self.assertRaises(ValueError): decode_pid_list(b)
        b.assigned=b.listed=2
        for ids in ([0,10],[10,10]):
            b.pids[:2]=ids
            with self.assertRaises(ValueError): decode_pid_list(b)
        b.assigned=b.listed=65
        with self.assertRaises(ValueError): decode_pid_list(b)

    def test_original_rejection_snapshot_and_policy_retained(self):
        owner=object.__new__(WindowsOwner)
        owner.assigned=True;owner.job=Mock()
        api=Mock()
        api.QueryInformationJobObject.return_value=(101,102,103,104)
        with patch.dict(sys.modules,{"win32job":api}):
            try: owner.members()
            except OwnershipError as exc:
                self.assertEqual(str(exc),"Unexpected job size")
                self.assertEqual(rejected_ids(owner,exc),{"count":4,"pids":[101,102,103,104]})
                self.assertIsNone(rejected_ids(object(),exc))
            else: self.fail("Existing ownership limit was bypassed")

    def test_no_job_or_unverified_lease_never_inspected(self):
        owner=Mock();owner.job=None
        with patch("aurex.job_diagnostics.native_pid_snapshot") as native:
            self.assertEqual(capture(owner,RuntimeError())["errors"],["No assigned owned job"])
            owner.job=Mock();owner.assigned=True
            owner.lease.verify.side_effect=OwnershipError("fixture")
            self.assertEqual(capture(owner,RuntimeError())["errors"],["Lease: OwnershipError"])
            native.assert_not_called()

    def test_actual_empty_native_job_counts(self):
        if sys.platform!="win32": self.skipTest("Windows Job Object diagnostic contract")
        import win32job as j
        job=j.CreateJobObject(None,"")
        try:
            got=native_pid_snapshot(job)
            self.assertEqual(got["assigned"],0)
            self.assertEqual(got["listed"],0)
            self.assertEqual(got["pids"],[])
            self.assertTrue(got["complete"])
        finally: job.Close()
