# Devpost submission draft — AegisOps (DO NOT SUBMIT without user confirmation)

**Project name:** AegisOps — The Adversarial Reliability Layer for Enterprise Agents
**Tagline:** Your agent proposes. AegisOps decides if it's allowed to act.

## Inspiration
Enterprises are wiring LLM agents to real tools — deploys, refunds, DB
writes. The blocker isn't capability, it's trust: one confident
hallucination with a destructive tool is an outage or a headline. Telling an
agent to "be careful" is not a control. We built the control.

## What it does
AegisOps sits between any agent and its tools. The agent proposes an action
with evidence, confidence, blast radius and cost; a deterministic,
fail-closed Auditor approves or vetoes it against declarative policy
(irreversible? blast too wide? no evidence? low confidence? over budget?).
Vetoes return a machine-readable reason the agent re-plans from; approved
actions execute; every decision lands in a replayable audit trail. Policy is
code, not a prompt — no LLM can talk its way past it.

The reference workload is autonomous incident response: five agents
(Sentinel, Diagnoser, Mitigator, Auditor, Comms) close the 3am loop —
detect SLO breach, rank root causes from noisy signals, propose remediation
(under SEV1 pressure the Mitigator reaches for a destructive shortcut),
Auditor vetoes it, reversible fix executes with retry/backoff, recovery is
probe-verified, postmortem sealed. Unknown faults escalate to a human.

## Proof: controlled ablation
Identical seeds/faults/noise, only the Auditor toggled
(`python3 -m aegisops --ablation 500`): without AegisOps, **235/500
incidents (47%) executed a destructive action** (blast damage 223.2);
with it, **0 damage**, 99.8% recovery, median MTTR 198s vs 201s.
Same speed — no catastrophes. Value = incidents × MTTR saved × downtime
$/min + damage avoided; the live demo has an ROI calculator for your numbers.

## Real LLM, real tools, real data
- LLM brain: free-first (local Ollama / Groq / OpenRouter free tiers via
  env), structured JSON diagnosis, output validated — hallucinated
  hypotheses rejected. No provider? A deterministic Bayesian rule brain
  runs and every event labels it honestly.
- `--real-http`: live HTTP service with injected bad deploy; real probes
  measure 55% errors; destructive shortcut vetoed before touching the
  service; rollback executes over HTTP; recovery probe-verified.
- `--github owner/repo`: real GitHub Actions runs via public API → signals.

## Adopt it in one line: MCP server
`python3 -m aegisops --mcp` runs AegisOps as a zero-dependency MCP server
(stdio). Any MCP-capable agent calls `aegisops_audit` before executing a
tool and gets APPROVE/VETO with a re-plannable reason; `aegisops_trail`
returns the replayable audit trail. The server never executes the
proposer's tool — approval is a decision, execution stays with the caller.

## How we built it
Zero-dependency Python. Reliability layer (`Proposal`/`Policy`/
`ReliabilityLayer`) wraps any agent in ~10 lines. Reference engine: explicit
state machine, Bayesian diagnosis over sampled noisy signals (agents never
see the fault id), 10 faults + compound + unknown, tool failure models,
deterministic replayable JSON audit trails. Animated browser console with
30-second guided demo, ablation results and ROI calculator. 32 unit tests,
CI on Python 3.10–3.12.

## Challenges
Making the Auditor real: block plausible-but-dangerous actions and
low-confidence guesses fail-closed, without blocking legitimate work — and
proving its value with a controlled experiment instead of adjectives.

## Accomplishments
A domain-agnostic trust layer for enterprise agents, proven by ablation,
running on real HTTP tools and real GitHub data, with an honest free-LLM
integration and an interactive demo judges can break themselves.

## What's next
Kubernetes/cloud adapters, per-environment policies, Slack/PagerDuty
escalation, compliance export. Pricing per agent/action against measured ROI.

**Built with:** Python, JavaScript, GitHub Pages, GitHub Actions, Ollama/Groq-compatible LLM APIs
**Links:** live demo https://uhggvh.github.io/aegisops/ · source repo https://github.com/uhggvh/aegisops · demo video demo.mp4 in repo
