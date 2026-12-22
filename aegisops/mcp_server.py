"""AegisOps as an MCP server — one-line adoption for any agent framework.

Zero-dependency JSON-RPC 2.0 over stdio (MCP protocol 2024-11-05).
Any MCP-capable agent (Claude Code, Cursor, custom harnesses) can ask
AegisOps to audit a proposed tool call *before* executing it:

    python3 -m aegisops --mcp

Tools exposed:
  aegisops_audit   audit one proposal -> APPROVE/VETO + re-plannable reason
  aegisops_trail   the replayable audit trail + summary for this session

The server never executes the proposer's tool itself: approval is a
decision, execution stays with the caller. That separation is the point —
the proposer is never the approver, and policy is deterministic code an
LLM cannot talk its way past.
"""
from __future__ import annotations
import json, sys
from .reliability import ReliabilityLayer, Policy, Proposal

PROTOCOL = "2024-11-05"

TOOLS = [
    {
        "name": "aegisops_audit",
        "description": ("Audit a proposed tool call against fail-closed policy "
                        "(irreversible? blast radius? evidence? confidence? "
                        "budget?) BEFORE executing it. Returns APPROVE or VETO "
                        "with a machine-readable reason to re-plan from."),
        "inputSchema": {
            "type": "object",
            "properties": {
                "tool": {"type": "string", "description": "tool the agent wants to call"},
                "blast_radius": {"type": "number", "minimum": 0, "maximum": 1,
                                 "description": "fraction of system/customers affected, 0..1"},
                "reversible": {"type": "boolean"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "evidence": {"type": "array", "items": {"type": "string"},
                             "description": "observations justifying the action"},
                "cost_usd": {"type": "number", "minimum": 0},
                "args": {"type": "object"},
                "proposer": {"type": "string"},
            },
            "required": ["tool", "blast_radius", "reversible", "confidence"],
        },
    },
    {
        "name": "aegisops_trail",
        "description": "Return this session's replayable audit trail and summary.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


class MCPServer:
    def __init__(self, layer: ReliabilityLayer | None = None):
        self.layer = layer or ReliabilityLayer()

    def handle(self, msg: dict) -> dict | None:
        method, mid = msg.get("method"), msg.get("id")
        if method == "notifications/initialized":
            return None
        if method == "initialize":
            return self._ok(mid, {
                "protocolVersion": PROTOCOL,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "aegisops", "version": "1.1.0"},
            })
        if method == "tools/list":
            return self._ok(mid, {"tools": TOOLS})
        if method == "tools/call":
            params = msg.get("params") or {}
            return self._ok(mid, self._call(params.get("name"),
                                           params.get("arguments") or {}))
        if method == "ping":
            return self._ok(mid, {})
        return {"jsonrpc": "2.0", "id": mid,
                "error": {"code": -32601, "message": f"method not found: {method}"}}

    def _call(self, name: str, a: dict) -> dict:
        if name == "aegisops_trail":
            return self._text({"summary": self.layer.summary(),
                               "trail": self.layer.trail})
        if name != "aegisops_audit":
            return self._text({"error": f"unknown tool: {name}"}, is_error=True)
        try:
            p = Proposal(tool=str(a["tool"]),
                         blast_radius=float(a["blast_radius"]),
                         reversible=bool(a["reversible"]),
                         confidence=float(a["confidence"]),
                         evidence=list(a.get("evidence") or []),
                         cost_usd=float(a.get("cost_usd") or 0.0),
                         args=dict(a.get("args") or {}),
                         proposer=str(a.get("proposer") or "mcp-agent"))
        except (KeyError, TypeError, ValueError) as e:
            return self._text({"decision": "VETO",
                               "reason": f"malformed proposal, fail-closed: {e}"},
                              is_error=True)
        # Audit-only: executor is a sentinel that must never run a real tool.
        result = self.layer.execute(p, lambda t, args: {"audited_only": True})
        return self._text({
            "decision": "APPROVE" if result["executed"] else "VETO",
            "reason": result["reason"],
            "record": result["record"],
            "summary": self.layer.summary(),
        })

    @staticmethod
    def _text(payload: dict, is_error: bool = False) -> dict:
        return {"content": [{"type": "text", "text": json.dumps(payload)}],
                "isError": is_error}

    @staticmethod
    def _ok(mid, result: dict) -> dict:
        return {"jsonrpc": "2.0", "id": mid, "result": result}

    def serve(self, stdin=None, stdout=None) -> None:
        stdin, stdout = stdin or sys.stdin, stdout or sys.stdout
        for line in stdin:
            line = line.strip()
            if not line:
                continue
            try:
                resp = self.handle(json.loads(line))
            except json.JSONDecodeError:
                resp = {"jsonrpc": "2.0", "id": None,
                        "error": {"code": -32700, "message": "parse error"}}
            if resp is not None:
                stdout.write(json.dumps(resp) + "\n")
                stdout.flush()


def main() -> None:
    MCPServer().serve()
