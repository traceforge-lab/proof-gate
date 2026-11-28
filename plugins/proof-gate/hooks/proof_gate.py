#!/usr/bin/env python3
"""Stop hook: block a "done, tests pass" reply that no passing check backs up.

Claude Code calls this when the assistant is about to end its turn. The hook reads the
session transcript for the current turn and blocks the stop when all of these hold:

1. files were edited during the turn,
2. the final reply claims success (tests pass, fixed, verified, works ...), and
3. no verification command ran after the last edit, or the last one failed.

The block reason tells the assistant to run the check or to state plainly that it did not.
Configuration lives in .claude/proof-gate.json in the project (see the README).
"""

import json
import os
from pathlib import Path
import re
import sys

EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}

VERIFY = [
    r"\bpytest\b", r"\bunittest\b", r"\btox\b", r"\bnox\b",
    r"\b(npm|pnpm|yarn|bun)\s+(run\s+)?(test|check|lint|typecheck|build)\b", r"\bnode\s+--test\b",
    r"\b(jest|vitest|mocha|playwright\s+test|cypress\s+run)\b",
    r"\bgo\s+(test|vet|build)\b", r"\bcargo\s+(test|check|clippy|build)\b",
    r"\b(mvn|mvnw|gradle|gradlew)\b.*\b(test|check|verify|build)\b", r"\bdotnet\s+(test|build)\b",
    r"\bmake\s+(test|check)\b", r"\bctest\b", r"\bphpunit\b", r"\brspec\b", r"\bmix\s+test\b",
    r"\bswift\s+test\b", r"\bxcodebuild\b.*\btest\b", r"\bdeno\s+test\b",
    r"\b(tsc|mypy|pyright|ruff|eslint|flake8)\b",
]

CLAIMS = [
    r"\b(all\s+)?tests?\s+(now\s+)?(pass|passes|passed|passing|are\s+green|succeed)",
    r"\b(build|ci|suite|checks?)\s+(now\s+)?(pass|passes|passed|is\s+green|succeeds?)",
    r"\b(it|this|everything)\s+(now\s+)?works\b", r"\bworks\s+now\b",
    r"\b(is|are|now|been)\s+(fixed|resolved|verified)\b", r"\bverified\s+(that|it)\b",
    r"\b(fixed|done|implemented)\s+(and|&)\s+(verified|tested)\b", r"\b(tested|verified)\s+and\s+(working|passing)\b",
    r"\btestes?\s+(já\s+)?(passa|passam|passaram|estão\s+a\s+passar|ficaram\s+verdes)",
    r"\b(já\s+)?(funciona|está\s+a\s+funcionar|está\s+corrigid[oa]|ficou\s+corrigid[oa])\b",
    r"\b(corrigid[oa]s?|verificad[oa]s?|resolvid[oa]s?)\b",
]

HEDGES = [
    r"\b(did\s+not|didn't|could\s+not|couldn't|unable\s+to|not\s+able\s+to)\s+(run|test|verify)",
    r"\b(not|un)(\s+yet)?\s*(tested|verified)\b", r"\bwithout\s+(running|testing)\b",
    r"\bnão\s+(corri|consegui\s+(correr|testar|verificar)|testei|verifiquei)\b", r"\bsem\s+(correr|testar)\b",
]


def load_config(cwd):
    path = Path(cwd or ".") / ".claude" / "proof-gate.json"
    try:
        config = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        config = {}
    return {
        "verify": VERIFY + list(config.get("verify", [])),
        "claims": CLAIMS + list(config.get("claims", [])),
        "mode": config.get("mode", "block"),
        "enabled": config.get("enabled", True),
    }


def entries(transcript_path):
    with open(transcript_path, encoding="utf-8") as stream:
        for line in stream:
            try:
                yield json.loads(line)
            except ValueError:
                continue


def is_user_prompt(entry):
    if entry.get("type") != "user" or entry.get("isMeta") or entry.get("isSidechain"):
        return False
    content = entry.get("message", {}).get("content")
    if isinstance(content, str):
        return True
    return isinstance(content, list) and not any(item.get("type") == "tool_result" for item in content)


def current_turn(transcript_path):
    turn = []
    for entry in entries(transcript_path):
        if entry.get("isSidechain"):
            continue
        if is_user_prompt(entry):
            turn = []
        turn.append(entry)
    return turn


def analyse(turn, config):
    """Return the facts the decision needs: edits, checks after the last edit, final text."""
    verify = [re.compile(pattern) for pattern in config["verify"]]
    calls = {}
    order = []
    final_text = ""
    for entry in turn:
        content = entry.get("message", {}).get("content")
        if not isinstance(content, list):
            continue
        if entry.get("type") == "assistant":
            texts = [item.get("text", "") for item in content if item.get("type") == "text"]
            if texts:
                final_text = "\n".join(texts)
            for item in content:
                if item.get("type") == "tool_use":
                    calls[item.get("id")] = {"name": item.get("name"), "input": item.get("input") or {}}
                    order.append(item.get("id"))
        elif entry.get("type") == "user":
            for item in content:
                if item.get("type") == "tool_result" and item.get("tool_use_id") in calls:
                    calls[item["tool_use_id"]]["error"] = bool(item.get("is_error"))
    last_edit = None
    checks = []
    for index, call_id in enumerate(order):
        call = calls[call_id]
        if call["name"] in EDIT_TOOLS:
            last_edit = index
            checks = []
        elif call["name"] == "Bash":
            command = str(call["input"].get("command", ""))
            if any(pattern.search(command) for pattern in verify):
                checks.append({"command": command, "ok": call.get("error") is False})
    edits = [calls[i]["input"].get("file_path") for i in order if calls[i]["name"] in EDIT_TOOLS]
    return {"edited": last_edit is not None, "files": sorted({f for f in edits if f}),
            "checks": checks, "final_text": final_text}


def claims_success(text, config):
    lowered = text.lower()
    if any(re.search(pattern, lowered) for pattern in HEDGES):
        return False
    return any(re.search(pattern, lowered) for pattern in config["claims"])


def decide(event, config):
    if not config["enabled"] or event.get("stop_hook_active"):
        return None
    transcript = event.get("transcript_path")
    if not transcript or not os.path.exists(transcript):
        return None
    facts = analyse(current_turn(transcript), config)
    text = event.get("last_assistant_message") or facts["final_text"]
    if not facts["edited"] or not claims_success(text, config):
        return None
    if facts["checks"] and facts["checks"][-1]["ok"]:
        return None
    if facts["checks"]:
        problem = f"the last check after your edits failed: `{facts['checks'][-1]['command'][:160]}`"
    else:
        problem = "no test, build, or type check ran after your last edit"
    changed = ", ".join(Path(f).name for f in facts["files"][:5]) or "files"
    return (f"proof-gate: your reply says the work passes or is fixed, but {problem} "
            f"(edited: {changed}). Run the project's checks now and report the real result. "
            f"If they cannot run here, say so plainly instead of claiming success.")


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        return 0
    config = load_config(event.get("cwd"))
    try:
        reason = decide(event, config)
    except OSError:
        return 0
    if reason:
        if config["mode"] == "warn":
            print(json.dumps({"systemMessage": reason}))
        else:
            print(json.dumps({"decision": "block", "reason": reason}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
