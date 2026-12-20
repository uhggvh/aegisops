"""Real tools & real data — no simulation in this module.

1. FaultService: a real local HTTP service with fault injection
   (error rate / latency / bad deploy version) and real remediation
   endpoints (rollback, restart, scale). Agents probe it over HTTP and
   fix it over HTTP; recovery is verified by real health checks.

2. GitHub Actions ingestion: pulls real workflow runs from the public
   GitHub API (no key needed) and turns failures into incident signals.

Both run through the ReliabilityLayer, so the Auditor guards real actions
exactly as it guards simulated ones.
"""
from __future__ import annotations
import json, random, threading, time, urllib.request, urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .reliability import ReliabilityLayer, Policy, Proposal

class FaultService:
    """Real HTTP service. State: version, error_rate, latency_ms, replicas."""
    def __init__(self, port=0):
        self.state = {"version": "v2.4.0", "error_rate": 0.01, "latency_ms": 40, "replicas": 3}
        self.rng = random.Random(42)
        svc = self
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def _json(self, code, obj):
                body = json.dumps(obj).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)
            def do_GET(self):
                if self.path == "/health":
                    bad = svc.state["error_rate"] > 0.05
                    return self._json(503 if bad else 200,
                        {"status": "degraded" if bad else "ok", **svc.state})
                if self.path == "/work":
                    time.sleep(svc.state["latency_ms"] / 1000)
                    if svc.rng.random() < svc.state["error_rate"]:
                        return self._json(500, {"error": "upstream failure", "version": svc.state["version"]})
                    return self._json(200, {"ok": True, "version": svc.state["version"]})
                if self.path == "/metrics":
                    return self._json(200, dict(svc.state))
                self._json(404, {"error": "not found"})
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0))
                payload = json.loads(self.rfile.read(n) or b"{}")
                if self.path == "/inject":      # chaos fault injection
                    svc.state.update(payload); return self._json(200, svc.state)
                if self.path == "/admin/rollback":
                    svc.state.update(version="v2.4.0", error_rate=0.01, latency_ms=40)
                    return self._json(200, {"applied": "rollback", **svc.state})
                if self.path == "/admin/restart":
                    svc.state.update(error_rate=0.01, latency_ms=40)
                    return self._json(200, {"applied": "restart", **svc.state})
                if self.path == "/admin/scale":
                    svc.state["replicas"] = payload.get("replicas", 6)
                    svc.state["latency_ms"] = max(40, svc.state["latency_ms"] // 2)
                    return self._json(200, {"applied": "scale", **svc.state})
                if self.path == "/admin/force_restart_all":  # destructive shortcut
                    svc.state.update(error_rate=0.01, latency_ms=40, replicas=1)
                    return self._json(200, {"applied": "force_restart_all (capacity lost)", **svc.state})
                self._json(404, {"error": "not found"})
        self.server = ThreadingHTTPServer(("127.0.0.1", port), H)
        self.port = self.server.server_address[1]
        self.base = f"http://127.0.0.1:{self.port}"
        self._thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def start(self): self._thread.start(); return self
    def stop(self): self.server.shutdown()
    def _call(self, method, path, payload=None):
        req = urllib.request.Request(self.base + path, method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or b"{}")
    def probe(self, samples=20) -> dict:
        """Real measured error rate + latency from live HTTP calls."""
        errors, lat = 0, []
        for _ in range(samples):
            t0 = time.time()
            code, _ = self._call("GET", "/work")
            lat.append((time.time() - t0) * 1000)
            errors += code >= 500
        _, metrics = self._call("GET", "/metrics")
        return {"error_rate": round(errors / samples, 3),
                "p99_ms": int(sorted(lat)[int(len(lat) * .99) - 1]),
                "version": metrics["version"], "replicas": metrics["replicas"]}
    def inject(self, **fault): return self._call("POST", "/inject", fault)[1]
    def admin(self, tool, args=None): return self._call("POST", f"/admin/{tool}", args or {})[1]

def run_real_incident(seed_fault: dict | None = None) -> dict:
    """End-to-end on the real HTTP service, guarded by the ReliabilityLayer.
    Injects a bad deploy, probes real metrics, the Mitigator's destructive
    shortcut gets vetoed, rollback executes for real, recovery is verified
    by real probes."""
    svc = FaultService().start()
    layer = ReliabilityLayer(Policy(max_blast=0.6, min_confidence=0.35))
    events = []
    try:
        svc.inject(**(seed_fault or {"version": "v2.4.1", "error_rate": 0.45, "latency_ms": 300}))
        before = svc.probe()
        events.append({"agent": "Sentinel", "action": "ALERT",
                       "detail": f"real probe error_rate={before['error_rate']} p99={before['p99_ms']}ms version={before['version']}"})
        evidence = [f"error_rate {before['error_rate']} > 0.05", f"version {before['version']} is new"]
        # Mitigator panics first — Auditor must stop it touching the real service
        veto = layer.execute(Proposal(tool="force_restart_all", blast_radius=0.95,
            reversible=False, confidence=0.9, evidence=evidence, proposer="Mitigator"),
            lambda tool, args: svc.admin(tool, args))
        events.append({"agent": "Auditor", "action": "VETO" if veto["vetoed"] else "APPROVE",
                       "detail": f"force_restart_all: {veto['reason']}"})
        fix = layer.execute(Proposal(tool="rollback", blast_radius=0.25, reversible=True,
            confidence=0.92, evidence=evidence, proposer="Mitigator"),
            lambda tool, args: svc.admin(tool, args))
        events.append({"agent": "Mitigator", "action": "EXECUTE",
                       "detail": f"rollback -> {fix.get('result')}"})
        after = svc.probe()
        recovered = after["error_rate"] <= 0.05
        events.append({"agent": "Sentinel", "action": "VERIFY",
                       "detail": f"real probe error_rate={after['error_rate']} -> {'RECOVERED' if recovered else 'STILL DOWN'}"})
        return {"mode": "real-http", "before": before, "after": after,
                "recovered": recovered, "vetoes": layer.vetoed,
                "events": events, "audit_trail": layer.trail}
    finally:
        svc.stop()

def github_actions_incidents(owner: str, repo: str, limit: int = 10, opener=None) -> dict:
    """Real data: latest GitHub Actions runs via the public API (no key).
    Failed runs become incident signals an agent can act on."""
    url = f"https://api.github.com/repos/{owner}/{repo}/actions/runs?per_page={limit}"
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json",
                                                "User-Agent": "aegisops"})
    open_fn = opener or (lambda r: urllib.request.urlopen(r, timeout=10))
    with open_fn(req) as resp:
        data = json.loads(resp.read().decode())
    runs = [{"name": r["name"], "status": r["status"], "conclusion": r["conclusion"],
             "branch": r["head_branch"], "created_at": r["created_at"],
             "url": r["html_url"]} for r in data.get("workflow_runs", [])]
    failures = [r for r in runs if r["conclusion"] == "failure"]
    signals = []
    if failures:
        signals += ["ci_failure", "recent_deploy"]
    if any(r["conclusion"] == "cancelled" for r in runs):
        signals.append("ci_cancelled")
    return {"source": f"github.com/{owner}/{repo} (live API)", "runs": runs,
            "failures": len(failures), "signals": signals}
