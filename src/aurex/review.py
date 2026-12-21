"""Actual CrewAI integration, restricted to offline qualification until broker approval."""
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from types import SimpleNamespace
from importlib.metadata import version
from typing import Literal
from pydantic import BaseModel, ConfigDict

class ReviewRejected(Exception):
    pass

# Qualification uses process-local disposable storage, not the host profile.
# CrewAI 1.15.44's paths module invokes appdirs even with tracing disabled.
# Replace only that module's appdirs binding, never the shared appdirs module.
_LOAD_LOCK=threading.RLock()
_CLASSES=None
_STORAGE=None
_INIT_FAILED=False
_STORAGE_NAME="aurex-offline-qualification"

def _load_crewai():
    global _CLASSES,_STORAGE,_INIT_FAILED
    with _LOAD_LOCK:
        for key in ("CREWAI_DISABLE_TELEMETRY","OTEL_SDK_DISABLED","DO_NOT_TRACK"):
            os.environ[key]="true" if key!="DO_NOT_TRACK" else "1"
        os.environ["CREWAI_TRACING_ENABLED"]="false"
        os.environ["CREWAI_STORAGE_DIR"]=_STORAGE_NAME
        if _INIT_FAILED:
            raise ReviewRejected("Previous CrewAI initialisation failed; restart required")
        if _CLASSES is not None:
            from crewai_core import paths,user_data
            if (Path(paths.db_storage_path()).resolve()!=Path(_STORAGE.name).resolve()
                    or not user_data.has_user_declined_tracing()):
                raise ReviewRejected("Qualification storage or tracing state changed")
            return _CLASSES
        try:
            if version("crewai")!="1.15.44":
                raise ReviewRejected("CrewAI storage adapter version not qualified")
            if "crewai" in sys.modules:
                raise ReviewRejected("CrewAI was imported outside AUREX qualification")
            import appdirs
            from crewai_core import paths
            if getattr(paths,"appdirs",None) is not appdirs:
                raise ReviewRejected("Unexpected CrewAI storage implementation")
            _STORAGE=tempfile.TemporaryDirectory(prefix="aurex-crewai-",ignore_cleanup_errors=True)
            root=Path(_STORAGE.name).resolve()
            def local_user_data_dir(appname=None,appauthor=None,*args,**kwargs):
                if appname!=_STORAGE_NAME or appauthor!="CrewAI" or args or kwargs:
                    raise ReviewRejected("Unexpected CrewAI application storage request")
                return str(root)
            paths.appdirs=SimpleNamespace(user_data_dir=local_user_data_dir)
            consent={"first_execution_done":True,"trace_consent":False,
                     "consent_question_answered":True}
            with (root/".crewai_user.json").open("x",encoding="utf-8") as f:
                json.dump(consent,f)
            if Path(paths.db_storage_path()).resolve()!=root:
                raise ReviewRejected("CrewAI storage escaped qualification directory")
            from crewai_core import user_data
            if not user_data.has_user_declined_tracing():
                raise ReviewRejected("CrewAI tracing opt-out not recognised")
            from crewai import Agent,Task,Crew,BaseLLM,Process
            _CLASSES=(Agent,Task,Crew,BaseLLM,Process)
            return _CLASSES
        except Exception:
            # A partly imported framework is not safe to retry in this process.
            _INIT_FAILED=True
            raise

class Verdict(BaseModel):
    model_config = ConfigDict(extra="forbid",strict=True)
    decision: Literal["investigate","defer"]
    reason_code: Literal["verify_terms","verify_costs","insufficient_evidence"]

class QualificationReviewer:
    """Only the local qualification harness supplies a deterministic responder.
    Not a protected inference broker or a production execution grant.
    """
    def __init__(self,responder):
        if not callable(responder):
            raise TypeError("Qualification responder required")
        self._responder=responder

    def review(self,candidate):
        # No source body, title, identity, credentials or executable tool access.
        facts={k:candidate[k] for k in ("expected_net_cents","expected_net_cents_per_hour")}
        try:
            Agent,Task,Crew,BaseLLM,Process=_load_crewai()
        except Exception as exc:
            raise ReviewRejected("CrewAI initialisation failed: "+type(exc).__name__) from None
        responder=self._responder
        calls=[0]
        class QualificationLLM(BaseLLM):
            def supports_function_calling(self):
                return False
            def get_context_window_size(self):
                # Fixture-only; not used as native token admission evidence.
                return 4096
            def call(self,messages,*args,**kwargs):
                if calls[0]>=2 or kwargs.get("tools") or kwargs.get("available_functions"):
                    raise ReviewRejected("Qualification budget or tool restriction")
                calls[0]+=1
                response=responder(messages)
                if not isinstance(response,str) or len(response)>1024:
                    raise ReviewRejected("Invalid qualification response")
                return response
        try:
            agent=Agent(role="Valuer",goal="Review unverified financial assumptions",
                backstory="Advisory reviewer; never executes or authorises transactions.",
                llm=QualificationLLM(model="aurex-offline-qualification"),
                tools=[],allow_delegation=False,allow_code_execution=False,
                max_iter=2,max_retry_limit=0,respect_context_window=False,verbose=False)
            task=Task(description="Review these hypothetical values: "+json.dumps(facts)+
                '. Return JSON only with decision investigate or defer, and reason_code verify_terms, verify_costs or insufficient_evidence. No tools.',
                expected_output="JSON advisory verdict",agent=agent,tools=[])
            crew=Crew(agents=[agent],tasks=[task],process=Process.sequential,
                memory=False,planning=False,share_crew=False,tracing=False,
                cache=False,verbose=False)
            result=crew.kickoff()
            verdict=Verdict.model_validate_json(result.raw)
            if not 1<=calls[0]<=2:
                raise ReviewRejected("Unexpected qualification call count")
        except (Exception,SystemExit) as exc:
            raise ReviewRejected("CrewAI qualification failed: "+type(exc).__name__) from None
        return {**verdict.model_dump(),"qualification_only":True,"calls":calls[0],"executable":False}
