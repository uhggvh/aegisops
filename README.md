# 🛡️ AegisOps — The Adversarial Reliability Layer for Enterprise Agents

**Your agent proposes. AegisOps decides if it's allowed to act. One of them exists to say NO.**

[![CI](https://github.com/uhggvh/aegisops/actions/workflows/ci.yml/badge.svg)](https://github.com/uhggvh/aegisops/actions)
![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![Deps](https://img.shields.io/badge/dependencies-0-green) ![License](https://img.shields.io/badge/license-MIT-lightgrey)

## The business problem
Enterprises are wiring LLM agents to real tools — deploys, refunds, database
writes, ticket closures. Capability is no longer the blocker; **trust** is.
One confident hallucination holding a destructive tool is an outage, a data
loss, a headline. Prompting an agent to "be careful" is not a control.

AegisOps is the control: an **adversarial reliability layer** between any
agent and its tools. The agent proposes an action with evidence, confidence,
blast radius and cost. A deterministic, fail-closed **Auditor** approves or
vetoes it against declarative policy (irreversible? blast too wide? no
evidence? low confidence? over budget?). Vetoes return a machine-readable
reason the agent re-plans from. Every decision lands in a replayable audit
trail compliance can actually read. **The proposer is never the approver —
and policy is code, so no LLM can talk its way past it.**

Wrap your own agent in ~10 lines (`aegisops/reliability.py`):
```python
layer = ReliabilityLayer(Policy(max_blast=0.6, budget_usd=50,
                                allowlist={"rollback", "scale_out", "refund"}))
result = layer.execute(Proposal(tool="rollback", blast_radius=0.25,
    reversible=True, confidence=0.9, evidence=["error_rate 0.42"]),
    executor=my_real_tool_fn)   # only runs if approved
```

## Proof, not claims: controlled ablation
Identical seeds, faults and 8% corrupted telemetry — the *only* difference
is the Auditor (`python3 -m aegisops --ablation 500`):

| 500 incidents/arm | Without AegisOps | With AegisOps |
|---|---|---|
| Destructive actions executed | **235 (47% of incidents)** | **0** |
| Total blast damage | 223.2 | **0.0** |
| Recovery rate (known faults) | 100% | 99.8% |
| Median MTTR | 201s | **198s** |

An unaudited agent "fixes" things by burning capacity and data in nearly
half of incidents. The layer removes the catastrophes at zero speed cost.

**Value formula (your numbers, no invented stats):**
`incidents/mo × MTTR saved × downtime $/min + damage avoided − layer cost`
— try the ROI calculator on the [live demo](https://uhggvh.github.io/aegisops/).

## Reference workload: autonomous incident response
Five agents close the 3am loop end-to-end — Sentinel (SLO burn-rate
detection), Diagnoser (probabilistic root-cause ranking), Mitigator (tool
execution with retry/backoff), **Auditor** (adversarial veto), Comms
(postmortem/escalation). 500-scenario chaos benchmark: 99.8% recovery,
417 vetoes / 0 unsafe executions, 100% of unknown faults escalated to a
human instead of guessed at, median MTTR 198s.

## Real LLM, real tools, real data (honestly labelled)
- **LLM brain** (`aegisops/llm.py`): free-first — local Ollama or any
  OpenAI-compatible free tier (Groq/OpenRouter) via env vars, structured
  JSON diagnosis, output validated (hallucinated hypotheses rejected).
  No provider configured? A deterministic Bayesian rule brain runs instead
  and every event says so. We never claim an LLM ran when it didn't.
  The LLM proposes; deterministic policy still approves.
- **Real HTTP fault service** (`--real-http`): a live local service with
  injected bad deploy (real 55% error rate measured by probes); the
  destructive shortcut is vetoed before it can touch the service, rollback
  executes over HTTP, recovery verified by real probes.
- **Real GitHub data** (`--github owner/repo`): live Actions runs from the
  public API turned into incident signals. No key needed.

## ▶ Live demo (30 seconds)
Open the [live console](https://uhggvh.github.io/aegisops/), hit
**“30-second guided demo”**: compound incident → panic shortcut **vetoed** →
sequential remediation → unknown fault **escalated**. Then run the ROI
calculator with your own downtime cost.

## Run (Python ≥3.10, zero dependencies)
```bash
python3 -m aegisops --ablation 500            # the controlled experiment
python3 -m aegisops --real-http               # real service, real probes
python3 -m aegisops --github actions/runner   # real GitHub Actions data
AEGISOPS_LLM_PROVIDER=ollama python3 -m aegisops --fault cert_expiry   # free local LLM
python3 -m aegisops --fault compound          # simulated reference workload
python3 -m aegisops --benchmark 500
python3 -m unittest discover -s tests -v      # 32 tests
```

## Why this wins in production
- **Separation of powers** — proposer ≠ approver, enforced by architecture.
- **Fail-closed** — missing evidence / destructive blast / over budget = veto.
- **Evidence or it didn't happen** — every proposal carries its evidence.
- **Honest uncertainty** — below confidence threshold it escalates to humans.
- **Replayable** — deterministic seeds; JSON audit trails in `examples/`.

License: MIT.

## MCP server

`python3 -m aegisops --mcp` — any MCP-capable agent can call `aegisops_audit` before executing a tool and get APPROVE/VETO with a re-plannable reason; `aegisops_trail` returns the audit trail.
