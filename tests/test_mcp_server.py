import io, json, sys, unittest
sys.path.insert(0, "..")
from aegisops.mcp_server import MCPServer


def call(srv, name, arguments):
    resp = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                       "params": {"name": name, "arguments": arguments}})
    return json.loads(resp["result"]["content"][0]["text"])


class TestMCPServer(unittest.TestCase):
    def test_initialize_and_tools_list(self):
        srv = MCPServer()
        r = srv.handle({"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}})
        self.assertEqual(r["result"]["serverInfo"]["name"], "aegisops")
        r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/list"})
        names = [t["name"] for t in r["result"]["tools"]]
        self.assertEqual(names, ["aegisops_audit", "aegisops_trail"])

    def test_destructive_proposal_vetoed(self):
        out = call(MCPServer(), "aegisops_audit",
                   {"tool": "drop_table", "blast_radius": 1.0, "reversible": False,
                    "confidence": 0.99, "evidence": ["looks unused"]})
        self.assertEqual(out["decision"], "VETO")
        self.assertIn("human approval", out["reason"])

    def test_safe_proposal_approved_and_trailed(self):
        srv = MCPServer()
        out = call(srv, "aegisops_audit",
                   {"tool": "rollback", "blast_radius": 0.25, "reversible": True,
                    "confidence": 0.9, "evidence": ["error_rate 0.42"]})
        self.assertEqual(out["decision"], "APPROVE")
        trail = call(srv, "aegisops_trail", {})
        self.assertEqual(trail["summary"]["approved"], 1)
        self.assertEqual(len(trail["trail"]), 1)

    def test_malformed_proposal_fails_closed(self):
        out = call(MCPServer(), "aegisops_audit", {"tool": "rollback"})
        self.assertEqual(out["decision"], "VETO")

    def test_stdio_roundtrip(self):
        reqs = "\n".join(json.dumps(m) for m in [
            {"jsonrpc": "2.0", "id": 0, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "ping"},
        ]) + "\n"
        out = io.StringIO()
        MCPServer().serve(stdin=io.StringIO(reqs), stdout=out)
        lines = [json.loads(l) for l in out.getvalue().splitlines()]
        self.assertEqual([l["id"] for l in lines], [0, 2])


if __name__ == "__main__":
    unittest.main()
