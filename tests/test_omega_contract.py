import unittest
from aurex.omega_contract import inference_request, model_response, ContractRejected
from aurex.inference.broker import Result

class OmegaContractTests(unittest.TestCase):
    def request(self, **updates):
        return inference_request({"prompt": "test", "maxOutputTokens": 32, **updates},
                                 ident="fixture-1", swarm="nexus")

    def test_host_identity_and_limit(self):
        req = self.request()
        self.assertEqual((req.ident, req.swarm, req.output, req.critical),
                         ("fixture-1", "nexus", 32, False))

    def test_reject_untrusted_fields(self):
        for fields in ({"swarm": "venture"}, {"critical": True}, {"tools": []}):
            with self.subTest(fields=fields), self.assertRaises(ContractRejected):
                self.request(**fields)

    def test_reject_invalid_ceiling(self):
        for value in (True, 0, 2049, None, "32"):
            with self.subTest(value=value), self.assertRaises(ContractRejected):
                self.request(maxOutputTokens=value)

    def test_reject_invalid_prompt(self):
        for value in ("", "x"*262145, None):
            with self.subTest(value=type(value)), self.assertRaises(ContractRejected):
                self.request(prompt=value)

    def test_completed_response(self):
        self.assertEqual(model_response(self.request(), Result("fixture-1", "completed", "answer", 12, 3)),
                         {"content": "answer", "usage": {"inputTokens": 12, "outputTokens": 3, "totalTokens": 15}})

    def test_reject_unverified_results(self):
        for result in (Result("other", "completed", "answer", 12, 3),
                       Result("fixture-1", "uncertain", "answer", 12, 3),
                       Result("fixture-1", "completed", "answer", None, 3),
                       Result("fixture-1", "completed", "answer", 12, 33),
                       Result("fixture-1", "completed", "answer", 12, 3, qualification_only=False)):
            with self.subTest(result=result), self.assertRaises(ContractRejected):
                model_response(self.request(), result)
