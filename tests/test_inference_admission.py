import unittest
from aurex.inference.admission import Calibration, AdmissionRejected, admit

class AdmissionTests(unittest.TestCase):
    def test_exact_context_boundary(self):
        c=Calibration("runtime",4096,2)
        self.assertEqual(admit(c,"runtime",4096,4000,94).reserved,4096)
        with self.assertRaises(AdmissionRejected):
            admit(c,"runtime",4096,4000,95)

    def test_bad_token_counts_and_identity(self):
        c=Calibration("runtime",4096,0)
        for n in (None,True,-1,0,1.2):
            with self.subTest(n=n), self.assertRaises(AdmissionRejected):
                admit(c,"runtime",4096,n,32)
        for identity,limit in (("other",4096),("runtime",8192)):
            with self.assertRaises(AdmissionRejected):
                admit(c,identity,limit,100,32)

    def test_calibration_is_conservative(self):
        c=Calibration.from_samples("runtime",4096,[(8,9),(20,20),(12,14)])
        self.assertEqual(c.overhead,2)
        with self.assertRaises(AdmissionRejected):
            Calibration.from_samples("runtime",4096,[(8,9)])
