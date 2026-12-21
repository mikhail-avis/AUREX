"""Loopback-only native KoboldCpp API; no retries, redirects or alternate model."""
from dataclasses import dataclass
import json
import time
import httpx

PORT=5017
BASE="http://127.0.0.1:"+str(PORT)
MAX_RESPONSE=8*1024*1024
class BackendError(RuntimeError): pass

def _number(value,minimum=0,maximum=2**63-1):
    if type(value) is not int or not minimum<=value<=maximum:
        raise BackendError("Invalid native numeric field")
    return value

@dataclass(frozen=True)
class Perf:
    idle:bool
    queue:int
    generations:int
    input_tokens:int
    output_tokens:int

class Kobold:
    def __init__(self,key,*,transport=None):
        if type(key) is not str or not key or len(key)>256:
            raise BackendError("Missing local instance credential")
        self._client=httpx.Client(base_url=BASE,transport=transport,trust_env=False,
            follow_redirects=False,timeout=httpx.Timeout(180.0,connect=3.0),
            headers={"Authorization":"Bearer "+key,"Accept":"application/json","Accept-Encoding":"identity"})
    def __enter__(self): return self
    def __exit__(self,*args): self.close()
    def close(self): self._client.close()
    def _request(self,method,path,payload=None):
        try:
            with self._client.stream(method,path,json=payload) as response:
                if response.status_code!=200 or response.headers.get("content-encoding","identity").lower()!="identity":
                    raise BackendError("Native backend refused request")
                buf=bytearray();deadline=time.monotonic()+185
                for chunk in response.iter_bytes(chunk_size=65536):
                    if len(buf)+len(chunk)>MAX_RESPONSE or time.monotonic()>deadline:
                        raise BackendError("Native response exceeded bounds")
                    buf.extend(chunk)
            result=json.loads(buf)
            if type(result) is not dict: raise BackendError("Invalid native response")
            return result
        except (httpx.HTTPError,ValueError,RecursionError) as exc:
            raise BackendError("Native transport or response uncertain") from None

    def identity(self):
        model=self._request("GET","/api/v1/model").get("result")
        v=self._request("GET","/api/extra/version")
        version=v.get("version")
        if (not isinstance(model,str) or not model.startswith("koboldcpp/") or len(model)>256
                or "ornith-1.5-9b-q4_k_m" not in model.lower()
                or v.get("result")!="KoboldCpp" or not isinstance(version,str) or not 1<=len(version)<=64):
            raise BackendError("Unexpected native model or backend")
        return model,version

    def context(self):
        return _number(self._request("GET","/api/extra/true_max_context_length").get("value"),128,1048576)

    def count(self,prompt):
        if type(prompt) is not str or not prompt or len(prompt.encode("utf-8"))>262144:
            raise BackendError("Invalid raw native prompt")
        data=self._request("POST","/api/extra/tokencount",{"prompt":prompt})
        n=_number(data.get("value"),1,1048576)
        ids=data.get("ids")
        if type(ids) is not list or len(ids)!=n or any(type(x) is not int or x<0 for x in ids):
            raise BackendError("Native count and token IDs disagree")
        return n

    def perf(self):
        data=self._request("GET","/api/extra/perf")
        idle=data.get("idle")
        if type(idle) not in (bool,int) or idle not in (0,1):
            raise BackendError("Native idle state uncertain")
        return Perf(bool(idle),_number(data.get("queue")),_number(data.get("total_gens")),
                    _number(data.get("last_input_count")),_number(data.get("last_token_count")))

    def generate(self,prompt,context,output,key):
        data=self._request("POST","/api/v1/generate",{
            "prompt":prompt,"max_context_length":context,"max_length":output,
            "temperature":0.0,"n":1,"genkey":key,"trim_stop":False})
        results=data.get("results")
        if (type(results) is not list or len(results)!=1 or type(results[0]) is not dict
                or type(results[0].get("text")) is not str):
            raise BackendError("Invalid native generation response")
        return results[0]["text"]
