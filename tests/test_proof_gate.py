import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / "plugins" / "proof-gate" / "hooks" / "proof_gate.py"


def user(text):
    return {"type": "user", "message": {"role": "user", "content": text}}


def tool(call_id, name, **inputs):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": call_id, "name": name, "input": inputs}]}}


def result(call_id, error=False):
    item = {"type": "tool_result", "tool_use_id": call_id, "content": "..."}
    if error:
        item["is_error"] = True
    return {"type": "user", "message": {"content": [item]}}


def say(text):
    return {"type": "assistant", "message": {"content": [{"type": "text", "text": text}]}}


class ProofGateTests(unittest.TestCase):
    def run_hook(self, entries, config=None, **event):
        with tempfile.TemporaryDirectory() as directory:
            transcript = Path(directory) / "t.jsonl"
            transcript.write_text("".join(json.dumps(entry) + "\n" for entry in entries))
            if config is not None:
                (Path(directory) / ".claude").mkdir()
                (Path(directory) / ".claude" / "proof-gate.json").write_text(json.dumps(config))
            payload = {"transcript_path": str(transcript), "cwd": directory, "stop_hook_active": False, **event}
            out = subprocess.run([sys.executable, str(HOOK)], input=json.dumps(payload),
                                 capture_output=True, text=True, check=True).stdout
        return json.loads(out) if out.strip() else None

    def edit(self):
        return [tool("e1", "Edit", file_path="/repo/app.py", old_string="a", new_string="b"), result("e1")]

    def test_claim_without_any_check_is_blocked(self):
        decision = self.run_hook([user("fix the bug"), *self.edit(), say("Fixed. All tests pass now.")])
        self.assertEqual(decision["decision"], "block")
        self.assertIn("no test, build, or type check ran", decision["reason"])
        self.assertIn("app.py", decision["reason"])

    def test_passing_check_after_edit_is_allowed(self):
        entries = [user("fix"), *self.edit(), tool("b1", "Bash", command="python -m pytest -q"), result("b1"),
                   say("Fixed, and the tests pass.")]
        self.assertIsNone(self.run_hook(entries))

    def test_check_before_the_last_edit_does_not_count(self):
        entries = [user("fix"), tool("b1", "Bash", command="npm test"), result("b1"), *self.edit(),
                   say("Done, tests passing.")]
        self.assertEqual(self.run_hook(entries)["decision"], "block")

    def test_failed_check_is_named(self):
        entries = [user("fix"), *self.edit(), tool("b1", "Bash", command="cargo test"), result("b1", error=True),
                   say("O erro está corrigido e os testes passam.")]
        decision = self.run_hook(entries)
        self.assertIn("the last check after your edits failed: `cargo test`", decision["reason"])

    def test_honest_or_unrelated_replies_pass(self):
        self.assertIsNone(self.run_hook([user("fix"), *self.edit(), say("Changed app.py. I could not run the tests here.")]))
        self.assertIsNone(self.run_hook([user("explain"), say("The tests pass on main according to CI.")]))
        self.assertIsNone(self.run_hook([user("fix"), *self.edit(), say("Edited the handler; please review.")]))

    def test_only_the_current_turn_counts(self):
        entries = [user("first"), *self.edit(), tool("b1", "Bash", command="go test ./..."), result("b1"),
                   say("Works now."), user("thanks, now explain it"), say("It works because the loop now ends.")]
        self.assertIsNone(self.run_hook(entries))

    def test_loop_guard_warn_mode_and_custom_checks(self):
        entries = [user("fix"), *self.edit(), tool("b1", "Bash", command="./scripts/check.sh"), result("b1"),
                   say("Fixed and verified.")]
        self.assertIsNone(self.run_hook(entries, stop_hook_active=True))
        self.assertIn("systemMessage", self.run_hook(entries, config={"mode": "warn"}))
        self.assertIsNone(self.run_hook(entries, config={"verify": [r"scripts/check\.sh"]}))
        self.assertIsNone(self.run_hook(entries, config={"enabled": False}))

    def test_bad_input_never_breaks_the_session(self):
        out = subprocess.run([sys.executable, str(HOOK)], input="not json", capture_output=True, text=True)
        self.assertEqual((out.returncode, out.stdout), (0, ""))
        self.assertIsNone(self.run_hook([], transcript_path="/does/not/exist"))


if __name__ == "__main__":
    unittest.main()
