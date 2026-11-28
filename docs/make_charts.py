"""Rebuild the README figure by running the hook on synthetic turns: python docs/make_charts.py"""

import json
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "docs"))
import svgchart  # noqa: E402

HOOK = ROOT / "plugins/proof-gate/hooks/proof_gate.py"


def user(text):
    return {"type": "user", "message": {"content": text}}


def tool(i, name, **inputs):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": i, "name": name, "input": inputs}]}}


def result(i, error=False):
    item = {"type": "tool_result", "tool_use_id": i, "content": ""}
    if error:
        item["is_error"] = True
    return {"type": "user", "message": {"content": [item]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


EDIT = [tool("e", "Edit", file_path="app.py"), result("e")]
CASES = [
    ("Edit, no check, “all tests pass”", [*EDIT, say("Fixed. All tests pass.")]),
    ("Edit, failing check, “fixed”", [*EDIT, tool("b", "Bash", command="pytest"), result("b", True), say("It is fixed now.")]),
    ("Check, then edit, “tests pass”", [tool("b", "Bash", command="npm test"), result("b"), *EDIT, say("Tests pass.")]),
    ("Edit, passing check, “tests pass”", [*EDIT, tool("b", "Bash", command="pytest"), result("b"), say("Tests pass.")]),
    ("Edit, “could not run the tests”", [*EDIT, say("Done. I could not run the tests here.")]),
    ("No edit, question answered", [say("The tests pass on main.")]),
]

rows = []
for label, entries in CASES:
    with tempfile.TemporaryDirectory() as directory:
        path = Path(directory) / "t.jsonl"
        path.write_text("".join(json.dumps(e) + "\n" for e in [user("task"), *entries]))
        out = subprocess.run([sys.executable, str(HOOK)], capture_output=True, text=True,
                             input=json.dumps({"transcript_path": str(path), "cwd": directory})).stdout
    blocked = bool(out.strip()) and json.loads(out).get("decision") == "block"
    without = ("warn", "ends: claim unchecked") if blocked else ("cell", "ends the turn")
    with_gate = ("bad", "✗ sent back to verify") if blocked else ("good", "✓ allowed")
    rows.append((label, [without, with_gate]))

svgchart.matrix(
    ROOT / "docs/decisions.svg",
    "What happens when Claude tries to end the turn",
    "Six transcripts run through the hook. Without it, every turn ends as written.",
    ["without ProofGate", "with ProofGate"], rows,
    [("warn", "unchecked claim accepted"), ("bad", "blocked once"), ("good", "allowed")],
    left=290,
)
print("wrote docs/decisions.svg")
