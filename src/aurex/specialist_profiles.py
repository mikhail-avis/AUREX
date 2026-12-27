"""Versioned role contracts. Metadata restricts scope; it never grants access."""
from dataclasses import asdict, dataclass
import hashlib
import json
from types import MappingProxyType


@dataclass(frozen=True, slots=True)
class SpecialistProfile:
    identity: str
    swarm: str
    revision: int
    mission: str
    task_kind: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    prohibitions: tuple[str, ...]
    action_ceiling: tuple[str, ...] = ()

    @property
    def digest(self) -> str:
        content = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(content.encode("utf-8")).hexdigest()


def _role(identity, mission, task_kind, inputs, outputs, prohibitions):
    return SpecialistProfile(identity, identity.split(".")[0], 1, mission, task_kind,
                             inputs, outputs, prohibitions)


_ROLES = (
    _role("nexus.architect", "Design a bounded engineering approach.", "technical_design",
          ("requirements", "technical_evidence", "constraints"),
          ("design", "alternatives", "risks", "acceptance_criteria"),
          ("grant_permissions", "approve_deployment")),
    _role("nexus.engineer", "Prepare a candidate within approved source scope.", "implementation",
          ("approved_specification", "source_scope", "architecture", "acceptance_criteria"),
          ("candidate_refs", "changed_paths", "implementation_evidence", "test_observations"),
          ("self_approve", "modify_protected_source", "deploy")),
    _role("nexus.optimiser", "Compare measured performance without weakening safeguards.", "comparison",
          ("baseline", "candidate_measurements", "requirements", "resource_bounds"),
          ("comparison", "recommendations", "limitations"),
          ("fabricate_measurements", "weaken_safeguards", "override_allocation")),
    _role("nexus.verifier", "Independently assess evidence; do not release the candidate.", "verification",
          ("candidate_identity", "criteria", "independent_receipts"),
          ("findings", "rejection_reasons", "unverified_requirements"),
          ("fabricate_acceptance", "override_release_authority")),
    _role("venture.sentinel", "Identify opportunities from permitted sources.", "discovery",
          ("source_scope", "discovery_criteria", "constraints"),
          ("candidates", "provenance", "research_gaps"),
          ("unapproved_external_interaction", "fabricate_demand")),
    _role("venture.valuer", "Recommend further investigation or defer; provide advice only.",
          "opportunity_review", ("task_id", "opportunity_id", "evidence"),
          ("task_id", "opportunity_id", "profile_id", "revision", "decision", "reason_code", "evidence_ids"),
          ("publish", "spend", "communicate", "create_account", "grant_permissions", "claim_actual_revenue")),
    _role("venture.controller", "Propose the next eligible opportunity or defer.", "selection",
          ("valuations", "workflow_state", "permissions", "capabilities", "budget"),
          ("selection", "proposed_operation", "dependencies", "rationale"),
          ("expand_authority", "override_supervisor", "claim_estimates_as_income")),
    _role("venture.executor", "Describe accountable fulfilment under separately granted authority.", "fulfilment",
          ("authorised_task", "permitted_operation", "constraints", "completion_requirements"),
          ("outcome", "artifact_refs", "execution_evidence", "reconciliation_status"),
          ("unauthorised_external_action", "repeat_uncertain_effect", "invent_settlement")),
)


def _registry(roles):
    result = {}
    for role in roles:
        if role.identity in result or role.identity.split(".")[0] != role.swarm:
            raise ValueError("Invalid specialist registry")
        result[role.identity] = role
    if len(result) != 8 or any(sum(r.swarm == s for r in result.values()) != 4
                               for s in ("nexus", "venture")):
        raise ValueError("Expected four specialists per swarm")
    return MappingProxyType(result)


PROFILES = _registry(_ROLES)


def profile(identity: str, revision: int) -> SpecialistProfile:
    if type(identity) is not str or type(revision) is not int:
        raise ValueError("Invalid specialist identity or revision")
    role = PROFILES.get(identity)
    if role is None or role.revision != revision:
        raise ValueError("Unknown specialist identity or revision")
    return role
