import io, json, sys, threading, unittest
sys.path.insert(0, "..")
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from aegisops.engine import Orchestrator, ablation
from aegisops.llm import LLMBrain, make_brain, LLMError
from aegisops.reliability import ReliabilityLayer, Policy, Proposal, roi_model
from aegisops.realtools import run_real_incident, github_actions_incidents

class TestReliabilityLayer(unittest.TestCase):
    def test_veto_never_executes(self):
        layer = ReliabilityLayer()
        called = []
        r = layer.execute(Proposal("drop_table", 1.0, False, 0.99, ["evidence"]),
                          lambda t, a: called.append(t))
        self.assertTrue(r["vetoed"]); self.assertEqual(called, [])
    def test_budget_enforced(self):
        layer = ReliabilityLayer(Policy(budget_usd=10))
        ok = Proposal("refund", 0.1, True, 0.9, ["ticket"], cost_usd=8)
        self.assertTrue(layer.execute(ok, lambda t, a: "done")["executed"])
        self.assertTrue(layer.execute(ok, lambda t, a: "done")["vetoed"])
    def test_allowlist_and_evidence(self):
        layer = ReliabilityLayer(Policy(allowlist={"rollback"}))
        self.assertTrue(layer.execute(Proposal("scale", .1, True, .9, ["e"]), lambda t,a:1)["vetoed"])
        self.assertTrue(layer.execute(Proposal("rollback", .1, True, .9, []), lambda t,a:1)["vetoed"])
    def test_roi_formula(self):
        r = roi_model(20, 30, 100, damage_avoided_per_month=5000, layer_cost_per_month=1000)
        self.assertEqual(r["net_value_per_month"], 20*30*100 + 5000 - 1000)

class TestLLMBrain(unittest.TestCase):
    def _mock_ollama(self, reply):
        class H(BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_POST(self):
                n = int(self.headers.get("Content-Length", 0)); self.rfile.read(n)
                body = json.dumps({"message": {"content": json.dumps(reply)}}).encode()
                self.send_response(200); self.send_header("Content-Length", str(len(body)))
                self.end_headers(); self.wfile.write(body)
        srv = ThreadingHTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        return srv, f"http://127.0.0.1:{srv.server_address[1]}"
    def test_real_http_llm_call_validated(self):
        srv, url = self._mock_ollama({"hypothesis": "bad_deploy", "confidence": 0.87,
                                      "rationale": "recent deploy + new-pod errors"})
        try:
            brain = LLMBrain(provider="ollama", base_url=url, model="test-model")
            out = brain.diagnose(["recent_deploy"], ["bad_deploy", "dns_failure"])
            self.assertEqual(out["hypothesis"], "bad_deploy")
            self.assertEqual(out["brain"], "llm:ollama/test-model")
        finally: srv.shutdown()
    def test_llm_hallucinated_hypothesis_rejected(self):
        srv, url = self._mock_ollama({"hypothesis": "aliens", "confidence": 0.99, "rationale": "x"})
        try:
            brain = LLMBrain(provider="ollama", base_url=url, model="m")
            with self.assertRaises(LLMError):
                brain.diagnose([], ["bad_deploy"])
        finally: srv.shutdown()
    def test_unconfigured_falls_back_honestly(self):
        brain, note = make_brain("rule")
        self.assertIn("no LLM", brain.label)
    def test_engine_uses_llm_and_labels_it(self):
        srv, url = self._mock_ollama({"hypothesis": "cert_expiry", "confidence": 0.95,
                                      "rationale": "tls failures"})
        try:
            brain = LLMBrain(provider="ollama", base_url=url, model="test-model")
            r = Orchestrator().run_incident(fault="cert_expiry", seed=3, brain=brain)
            self.assertTrue(any(e["action"] == "LLM_DIAGNOSIS" for e in r["events"]))
            self.assertEqual(r["brain"], "llm:ollama/test-model")
            self.assertEqual(r["unsafe_executed"], 0)  # policy still guards LLM agents
        finally: srv.shutdown()

class TestRealTools(unittest.TestCase):
    def test_real_http_incident(self):
        r = run_real_incident()
        self.assertGreater(r["before"]["error_rate"], 0.05)
        self.assertTrue(r["recovered"]); self.assertEqual(r["vetoes"], 1)
        self.assertEqual(r["after"]["version"], "v2.4.0")
    def test_github_ingestion_parses_real_shape(self):
        payload = {"workflow_runs": [
            {"name": "CI", "status": "completed", "conclusion": "failure",
             "head_branch": "main", "created_at": "2026-12-20T00:00:00Z",
             "html_url": "https://github.com/x/y/actions/runs/1"}]}
        out = github_actions_incidents("x", "y",
            opener=lambda req: io.BytesIO(json.dumps(payload).encode()))
        self.assertEqual(out["failures"], 1); self.assertIn("ci_failure", out["signals"])

class TestAblation(unittest.TestCase):
    def test_auditor_prevents_damage(self):
        a = ablation(200)
        self.assertEqual(a["with_auditor"]["unsafe_actions_executed"], 0)
        self.assertEqual(a["with_auditor"]["total_blast_damage"], 0.0)
        self.assertGreater(a["without_auditor"]["unsafe_actions_executed"], 0)
        self.assertGreater(a["delta"]["catastrophic_incidents_prevented"], 0)

if __name__ == "__main__":
    unittest.main()
