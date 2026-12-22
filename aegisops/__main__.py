import argparse, json, sys
from .engine import Orchestrator, FAULTS, ablation
from .llm import make_brain
def main():
    p = argparse.ArgumentParser(prog="aegisops",
        description="AegisOps — adversarial reliability layer for enterprise agents")
    p.add_argument("--fault", choices=list(FAULTS)+["unknown","compound"], default="bad_deploy")
    p.add_argument("--seed", type=int, default=7)
    p.add_argument("--noise", type=float, default=0.0, help="telemetry corruption rate 0..1")
    p.add_argument("--benchmark", type=int, metavar="N")
    p.add_argument("--ablation", type=int, metavar="N", help="Auditor ON vs OFF, identical seeds")
    p.add_argument("--real-http", action="store_true", help="run against a real local HTTP service with fault injection")
    p.add_argument("--github", metavar="OWNER/REPO", help="ingest real GitHub Actions runs as incident signals")
    p.add_argument("--llm", choices=["auto","llm","rule"], default="auto",
                   help="auto: use configured free LLM (Ollama/Groq/OpenRouter) else labelled rule brain")
    p.add_argument("--no-auditor", action="store_true", help="ablation arm: execute unaudited (dangerous)")
    p.add_argument("--json", action="store_true")
    p.add_argument("--mcp", action="store_true", help="run as MCP server (stdio) so any agent framework can audit proposals")
    a = p.parse_args()
    if a.mcp:
        from .mcp_server import main as mcp_main; mcp_main(); return
    orch = Orchestrator()
    if a.benchmark:
        print(json.dumps(orch.benchmark(a.benchmark), indent=2)); return
    if a.ablation:
        print(json.dumps(ablation(a.ablation), indent=2)); return
    if a.real_http:
        from .realtools import run_real_incident
        r = run_real_incident()
        print(json.dumps(r, indent=2) if a.json else
              "\n".join(f"[{e['agent']}] {e['action']}: {e['detail']}" for e in r["events"]) +
              f"\nRECOVERED={r['recovered']} vetoes={r['vetoes']} (real HTTP service, real probes)")
        return
    if a.github:
        from .realtools import github_actions_incidents
        owner, repo = a.github.split("/", 1)
        print(json.dumps(github_actions_incidents(owner, repo), indent=2)); return
    brain, note = make_brain(a.llm)
    faults = ["bad_deploy","cache_stampede"] if a.fault=="compound" else [a.fault]
    r = orch.run_incident(seed=a.seed, faults=faults, noise=a.noise,
                          auditor=not a.no_auditor, brain=brain)
    if a.json:
        r["brain_note"] = note; print(json.dumps(r, indent=2)); return
    print(f"INCIDENT: {r['label']}  recovered={r['recovered']} escalated={r['escalated']} "
          f"MTTR={r['mttr_s']}s vetoes={r['vetoes']} damage={r['damage']} brain={r['brain']}")
    for e in r["events"]:
        print(f"  t+{e['t']:6.1f}s [{e['agent']:<10}] {e['action']:<14} {e['detail']}")
if __name__ == "__main__":
    sys.exit(main())
