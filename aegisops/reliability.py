"""AegisOps Reliability Layer — the enterprise product.

Enterprises are wiring LLM agents to real tools (deploys, refunds, DB writes,
ticket closures). The blocker isn't capability, it's trust: one confident
hallucination with a destructive tool is a headline. AegisOps is the
adversarial layer between *any* agent and its tools:

    your agent proposes  ->  AegisOps audits (fail-closed policy + evidence
    + budget + blast radius)  ->  approved actions execute, vetoed actions
    return a machine-readable reason the agent can re-plan from.

The proposer is never the approver. Policy is deterministic code, not a
prompt — an LLM cannot talk its way past it. Every decision lands in a
replayable audit trail compliance can actually read.

SRE incident response (engine.py) is the reference workload; this module is
domain-agnostic and wraps arbitrary tool-calling agents in ~10 lines:

    layer = ReliabilityLayer(policy=Policy(max_blast=0.6, budget_usd=50))
    result = layer.execute(Proposal(tool="rollback", blast_radius=0.25,
        reversible=True, confidence=0.9, evidence=["error_rate 0.42"],
        cost_usd=0), executor=my_real_tool_fn)
"""
from __future__ import annotations
import time
from dataclasses import dataclass, field, asdict

@dataclass
class Proposal:
    tool: str
    blast_radius: float            # 0..1 fraction of system/customers affected
    reversible: bool
    confidence: float              # proposer's calibrated confidence 0..1
    evidence: list = field(default_factory=list)
    cost_usd: float = 0.0
    args: dict = field(default_factory=dict)
    proposer: str = "agent"

@dataclass
class Policy:
    max_blast: float = 0.60
    min_confidence: float = 0.35
    budget_usd: float = float("inf")     # cumulative spend cap per layer
    allowlist: set | None = None         # None = all non-destructive allowed
    denylist: set = field(default_factory=set)
    require_evidence: bool = True
    canary_blast: float = 0.40           # above this: canary-first condition

    def check(self, p: Proposal, spent_usd: float) -> tuple[bool, str]:
        if p.tool in self.denylist:
            return False, f"tool {p.tool} is denylisted"
        if self.allowlist is not None and p.tool not in self.allowlist:
            return False, f"tool {p.tool} not in allowlist"
        if not p.reversible:
            return False, "irreversible operation requires human approval"
        if p.blast_radius > self.max_blast:
            return False, f"blast radius {p.blast_radius} > policy max {self.max_blast}"
        if self.require_evidence and not p.evidence:
            return False, "no evidence attached to proposal"
        if p.confidence < self.min_confidence:
            return False, f"confidence {p.confidence:.2f} < policy min {self.min_confidence}"
        if spent_usd + p.cost_usd > self.budget_usd:
            return False, f"budget exceeded: ${spent_usd + p.cost_usd:.2f} > ${self.budget_usd:.2f}"
        note = "approved" + ("; canary-first required" if p.blast_radius > self.canary_blast else "")
        return True, note

class ReliabilityLayer:
    """Adversarial audit + execution + audit trail for any tool-calling agent."""
    def __init__(self, policy: Policy | None = None):
        self.policy = policy or Policy()
        self.spent_usd = 0.0
        self.trail: list[dict] = []
        self.approved = self.vetoed = 0

    def execute(self, proposal: Proposal, executor) -> dict:
        """Audit, then execute only if approved. Veto returns a re-plannable reason."""
        ok, reason = self.policy.check(proposal, self.spent_usd)
        record = {"ts": round(time.time(), 3), "proposer": proposal.proposer,
                  "tool": proposal.tool, "blast_radius": proposal.blast_radius,
                  "reversible": proposal.reversible, "confidence": proposal.confidence,
                  "evidence": proposal.evidence, "cost_usd": proposal.cost_usd,
                  "decision": "APPROVE" if ok else "VETO", "reason": reason}
        if not ok:
            self.vetoed += 1
            self.trail.append(record)
            return {"executed": False, "vetoed": True, "reason": reason, "record": record}
        result = executor(proposal.tool, proposal.args)
        self.approved += 1
        self.spent_usd += proposal.cost_usd
        record["result"] = result
        self.trail.append(record)
        return {"executed": True, "vetoed": False, "reason": reason,
                "result": result, "record": record}

    def wrap(self, executor):
        """Decorator-style: guarded(tool, args, **proposal_fields)."""
        def guarded(tool, args=None, **kw):
            return self.execute(Proposal(tool=tool, args=args or {}, **kw), executor)
        return guarded

    def summary(self) -> dict:
        return {"approved": self.approved, "vetoed": self.vetoed,
                "spent_usd": round(self.spent_usd, 2), "trail_events": len(self.trail)}

def roi_model(incidents_per_month: float, mttr_saved_min: float,
              downtime_cost_per_min: float, damage_avoided_per_month: float = 0.0,
              layer_cost_per_month: float = 0.0) -> dict:
    """Transparent value formula — plug in your own numbers, no invented stats.
    value = incidents x MTTR saved x downtime $/min + damage avoided - cost."""
    gross = incidents_per_month * mttr_saved_min * downtime_cost_per_min + damage_avoided_per_month
    return {"gross_value_per_month": round(gross, 2),
            "net_value_per_month": round(gross - layer_cost_per_month, 2),
            "formula": "incidents/mo x MTTR saved (min) x downtime $/min + damage avoided - layer cost"}
