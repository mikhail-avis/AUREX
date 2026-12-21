import json
import unittest
import httpx
from aurex.inference.kobold import Kobold, BackendError

class KoboldTests(unittest.TestCase):
    def test_native_raw_payload_and_usage(self):
        seen=[]
        def handler(req):
            seen.append(req)
            path=req.url.path
            if path.endswith("tokencount"): return httpx.Response(200,json={"value":3,"ids":[1,2,3]})
            if path.endswith("true_max_context_length"): return httpx.Response(200,json={"value":4096})
            if path.endswith("/model"): return httpx.Response(200,json={"result":"koboldcpp/Ornith-1.5-9B-Q4_K_M"})
            if path.endswith("/version"): return httpx.Response(200,json={"result":"KoboldCpp","version":"fixture"})
            if path.endswith("/generate"): return httpx.Response(200,json={"results":[{"text":"fixture"}]})
            if path.endswith("/perf"): return httpx.Response(200,json={"idle":1,"queue":0,"total_gens":1,"last_input_count":3,"last_token_count":1})
            raise AssertionError(path)
        with Kobold("fixture-key",transport=httpx.MockTransport(handler)) as k:
            self.assertEqual(k.count("raw"),3)
            self.assertEqual(k.context(),4096)
            self.assertEqual(k.identity()[0],"koboldcpp/Ornith-1.5-9B-Q4_K_M")
            self.assertEqual(k.generate("raw",4096,8,"id"),"fixture")
            self.assertEqual(k.perf().input_tokens,3)
        request=next(r for r in seen if r.url.path.endswith("/generate"))
        self.assertEqual(json.loads(request.content)["prompt"],"raw")
        self.assertEqual(request.headers["authorization"],"Bearer fixture-key")
        self.assertTrue(all(r.url.host=="127.0.0.1" for r in seen))

    def test_reject_malformed_native_count(self):
        with Kobold("fixture",transport=httpx.MockTransport(lambda r:httpx.Response(200,json={"value":True}))) as k:
            with self.assertRaises(BackendError): k.count("raw")

    def test_no_redirect_or_retry(self):
        calls=[]
        def fail(req):
            calls.append(req);return httpx.Response(302,headers={"location":"https://example.com"})
        with Kobold("fixture",transport=httpx.MockTransport(fail)) as k:
            with self.assertRaises(BackendError): k.count("raw")
        self.assertEqual(len(calls),1)
