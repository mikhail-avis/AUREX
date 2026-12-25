"""Qualification-only Omega 1.10.0 boundary; no transport or runtime activation."""
from aurex.inference.scheduler import Request
from aurex.inference.broker import Result

OMEGA_REVISION = "afcb1fbb5abe136dfb9aeb81d95aa8d2beb93b4b"

class ContractRejected(ValueError):
    pass

def inference_request(payload, *, ident, swarm):
    """Accept only host-rendered text and an explicit output ceiling.
    
    Identity and swarm must come from the trusted host, never model metadata.
    Rendering Omega messages and authenticating callers are separate gates.
    """
    if type(payload) is not dict or set(payload) != {"prompt", "maxOutputTokens"}:
        raise ContractRejected("Unsupported qualification request fields")
    try:
        return Request(ident, swarm, payload["prompt"], payload["maxOutputTokens"])
    except (ValueError, TypeError, UnicodeError) as exc:
        raise ContractRejected("Invalid qualification request") from exc

def model_response(request, result):
    """Project only a matching, completed qualification result; no tool effects."""
    if (type(request) is not Request or type(result) is not Result
            or result.ident != request.ident or result.status != "completed"
            or result.qualification_only is not True or type(result.text) is not str
            or type(result.input_tokens) is not int or result.input_tokens < 0
            or type(result.output_tokens) is not int
            or not 0 <= result.output_tokens <= request.output):
        raise ContractRejected("Unverified qualification response")
    return {"content": result.text, "usage": {
        "inputTokens": result.input_tokens, "outputTokens": result.output_tokens,
        "totalTokens": result.input_tokens + result.output_tokens}}
