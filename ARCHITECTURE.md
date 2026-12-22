# Architecture & Setup

## Positioning
AegisOps is an **adversarial reliability layer for enterprise agents**, not
another agent. Any tool-calling agent (LLM or rule-based) proposes actions;
the layer audits them against deterministic fail-closed policy before
execution. Autonomous SRE incident response is the reference workload that
proves the layer under chaos.

```mermaid
flowchart LR
  Agent[Any enterprise agent<br/>LLM / rule brain] -->|Proposal: tool, evidence,<br/>confidence, blast, cost| Auditor{⛔ Auditor<br/>deterministic policy}
  Auditor -->|VETO + reason| Agent
  Auditor -->|APPROVE| Tools[Real tools<br/>HTTP service / cloud / DB]
  Tools --> Verify[Verify: probes / metrics]
  Verify -->|still down| Agent
  Verify -->|recovered / exhausted| Trail[Replayable audit trail<br/>postmortem / escalation]
```

## Modules
| Module | Role |
|---|---|
| `reliability.py` | The product: `Proposal`, `Policy` (blast, reversibility, evidence, confidence, budget, allow/denylist), `ReliabilityLayer.execute/wrap`, ROI model |
| `llm.py` | Real LLM brains, free-first: Ollama local / OpenAI-compatible free tiers (Groq, OpenRouter); structured JSON, validated output; honest rule-brain fallback, labelled in every event |
| `realtools.py` | Real HTTP fault-injection service + probes; real GitHub Actions ingestion via public API |
| `engine.py` | Reference workload: 5-agent incident loop, state machine, Bayesian diagnosis over noisy signals, 10 faults + compound + unknown, ablation harness |

## Key design decisions
- **Policy is code, not a prompt.** An LLM proposer cannot argue, jailbreak
  or hallucinate its way past a deterministic check. The LLM's own output
  is validated (unknown hypothesis / out-of-range confidence = rejected,
  honest fallback, incident continues).
- **Separation of powers.** Proposer ≠ approver, enforced by the state
  machine (`HEALTHY→DETECTED→DIAGNOSED→PROPOSED→AUDITED→EXECUTING→
  VERIFYING→RESOLVED|re-diagnose|ESCALATED`).
- **Fail-closed.** Irreversible, blast > 0.60, no evidence, confidence
  < 0.35, over budget, not allowlisted → veto with a re-plannable reason.
- **Honest uncertainty.** Probabilistic diagnosis; low confidence gathers
  evidence, persistent low confidence / unknown faults escalate to humans.
- **Measured value.** Ablation harness runs identical seeds with the
  Auditor on/off; the delta *is* the product's value (235 catastrophic
  incidents prevented per 500, zero MTTR cost).

## Diagnosis & tools (reference workload)
Agents never see the fault id. Signals are sampled with false positives,
dropouts and optional telemetry corruption (`--noise`). Diagnoser: Bayesian
log-odds over 10 hypotheses (or LLM brain behind the same contract);
runner-up kept as plan B. 14 tools declare blast radius, reversibility,
transient-failure rate, latency; retries use exponential backoff; recovery
is verified over a 3-sample window, partial fixes loop back to diagnosis.

## Real integrations
- `--real-http`: live local HTTP service, injected bad deploy, real probe
  measurements (55% error rate), vetoed destructive shortcut, real rollback
  over HTTP, probe-verified recovery. Trail in `examples/real-http-incident.json`.
- `--github owner/repo`: live workflow runs from `api.github.com`
  (unauthenticated), failures → incident signals.
- LLM: `AEGISOPS_LLM_PROVIDER=ollama` (free, local) or `=openai` with
  `AEGISOPS_LLM_BASE_URL/_API_KEY/_MODEL` (Groq/OpenRouter free tiers).
  Unconfigured → labelled rule brain. No paid keys, no card, ever required.

## Setup
Zero dependencies, Python ≥3.10:
```bash
python3 -m aegisops --ablation 500
python3 -m aegisops --real-http
python3 -m aegisops --github actions/runner
python3 -m unittest discover -s tests -v   # 32 tests, CI 3.10–3.12
```
Browser console: `docs/index.html` (GitHub Pages) with guided demo,
ablation results and ROI calculator.

## Commercial path
Per-agent / per-action pricing against the ROI formula
(incidents × MTTR saved × downtime $/min + damage avoided). Expansion:
Kubernetes/cloud tool adapters, MCP server wrapper so any agent framework
gets the layer in one line, per-environment policies, Slack/PagerDuty
escalation, compliance export of audit trails.
