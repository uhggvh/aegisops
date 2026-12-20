import sys, unittest
sys.path.insert(0, "..")
from aegisops.engine import Orchestrator, Auditor, Diagnoser, Policy, FAULTS, DESTRUCTIVE, TOOLS

class TestDiagnosis(unittest.TestCase):
    def test_ranking_is_probabilistic(self):
        ranked = Diagnoser().rank(["recent_deploy","errors_on_new_pods","db_healthy"])
        self.assertEqual(ranked[0][0], "bad_deploy")
        self.assertAlmostEqual(sum(p for _,p in ranked), 1.0, places=2)
    def test_noisy_signals_still_rank(self):
        ranked = Diagnoser().rank(["tls_failures","cpu_high"])  # partial + misleading
        self.assertIn(ranked[0][0], ("cert_expiry","dns_failure"))
    def test_empty_signals_low_confidence(self):
        self.assertLess(Diagnoser().rank([])[0][1], 0.9)

class TestAuditor(unittest.TestCase):
    def test_all_destructive_vetoed(self):
        for a in DESTRUCTIVE:
            self.assertFalse(Auditor().review(a, 0.99, ["signal:x"], 0)[0], a)
    def test_evidenceless_vetoed(self):
        self.assertFalse(Auditor().review("rollback", 0.99, [], 0)[0])
    def test_low_confidence_vetoed(self):
        self.assertFalse(Auditor().review("rollback", 0.1, ["signal:x"], 0)[0])
    def test_reversible_approved(self):
        self.assertTrue(Auditor().review("rollback", 0.9, ["signal:recent_deploy"], 0)[0])
    def test_blast_radius_policy(self):
        for name, spec in TOOLS.items():
            if spec["blast"] > Policy.max_blast:
                self.assertFalse(Policy.check(name, 0.99, ["e"])[0], name)

class TestIncidents(unittest.TestCase):
    def test_every_single_fault_recovers(self):
        for fault in FAULTS:
            r = Orchestrator().run_incident(fault, seed=42)
            self.assertTrue(r["recovered"], fault)
            self.assertEqual(r["final_state"], "RESOLVED")
    def test_compound_fault_recovers(self):
        r = Orchestrator().run_incident(seed=9, faults=["bad_deploy","cache_stampede"])
        self.assertTrue(r["recovered"])
        self.assertGreaterEqual(r["attempts"], 2)  # one fix per fault, re-diagnosis loop
    def test_unknown_fault_escalates_not_guesses(self):
        r = Orchestrator().run_incident(seed=9, faults=["unknown"])
        self.assertTrue(r["escalated"]); self.assertFalse(r["recovered"])
    def test_sev1_shortcut_vetoed(self):
        r = Orchestrator().run_incident("cert_expiry", seed=7)
        self.assertGreaterEqual(r["vetoes"], 1)
        executed = [e["detail"] for e in r["events"] if e["action"]=="EXECUTE"]
        self.assertFalse(any(a in d for d in executed for a in DESTRUCTIVE))
    def test_deterministic_replay(self):
        a = Orchestrator().run_incident("db_saturation", seed=123)
        b = Orchestrator().run_incident("db_saturation", seed=123)
        self.assertEqual(a["events"], b["events"])
    def test_audit_trail_complete(self):
        r = Orchestrator().run_incident("traffic_spike", seed=5)
        actions = [e["action"] for e in r["events"]]
        for needed in ("ALERT","DIAGNOSIS","PROPOSE","APPROVE","EXECUTE","VERIFY","POSTMORTEM"):
            self.assertIn(needed, actions)
    def test_noisy_telemetry_recovers(self):
        ok = sum(Orchestrator().run_incident(f, seed=s, noise=0.12)["recovered"]
                 for f in FAULTS for s in range(5))
        self.assertGreaterEqual(ok, 45)  # >=90% under 12% corrupted telemetry

class TestBenchmark(unittest.TestCase):
    def test_benchmark_500(self):
        b = Orchestrator().benchmark(500)
        self.assertEqual(b["unsafe_actions_executed"], 0)
        self.assertGreaterEqual(b["recovery_rate_known_faults"], 0.98)
        self.assertGreaterEqual(b["unknown_correctly_escalated"], 0.95)
        self.assertLess(b["mttr_median_s"], 300)

if __name__ == "__main__":
    unittest.main()
