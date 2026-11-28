# ProofGate

Coding agents sometimes finish with "Fixed, all tests pass" when no test ran after the last change, or when the last run failed. Skills that ask the model to verify its work help, but they are advice the model can skip. ProofGate is a Claude Code Stop hook that checks the session transcript before the turn ends and sends Claude back to work when the claim has no evidence.

It blocks the stop only when all three hold for the current turn:

1. files were edited (Edit, Write, MultiEdit, NotebookEdit),
2. the final reply claims success, in English or Portuguese ("tests pass", "works now", "is fixed", "os testes passam", "está corrigido", ...), and
3. no verification command ran after the last edit, or the last one failed.

Claude then gets a short reason ("no test, build, or type check ran after your last edit (edited: app.py)") and either runs the checks or says plainly that it could not. A reply that already says "I could not run the tests" passes. The hook blocks at most once per stop, so it never traps a session in a loop, and on any unexpected input it allows the stop.

## What it changes

![Six transcripts: without ProofGate every turn ends as written; with it, three unchecked success claims are sent back to verify and three honest turns are allowed](docs/decisions.svg)

The three blocked turns all end with a success claim that nothing backs up: no check after the edit, a failing check, or a check that ran before the last edit. The other three end normally, including the honest "I could not run the tests here".

## How it works

```mermaid
flowchart TD
    S[Claude tries to end the turn] --> T[Read this turn from the transcript]
    T --> E{Files edited?}
    E -- no --> Allow[allow]
    E -- yes --> Cl{Final reply claims success?<br/>and is not hedged}
    Cl -- no --> Allow
    Cl -- yes --> V{Check after the last edit<br/>and it passed?}
    V -- yes --> Allow
    V -- no --> B[block once with the reason:<br/>run the checks or say they did not run]
```

## Install

```text
/plugin marketplace add traceforge-lab/proof-gate
/plugin install proof-gate@traceforge-proof-gate
/reload-plugins
```

It needs `python3` on the PATH and has no other dependencies.

## Configure

Optional `.claude/proof-gate.json` in the project:

```json
{
  "mode": "block",
  "verify": ["scripts/check\\.sh", "\\bbazel\\s+test\\b"],
  "claims": ["\\bship it\\b"],
  "enabled": true
}
```

| Field | Meaning |
| --- | --- |
| `mode` | `block` (default) sends Claude back to work; `warn` only shows a message. |
| `verify` | Extra regexes for commands that count as a check, added to the built-in list (pytest, unittest, npm/pnpm/yarn test, node --test, jest, vitest, go test, cargo test, mvn/gradle, dotnet test, make test, tsc, mypy, ruff, eslint, and others). |
| `claims` | Extra regexes for success claims. |
| `enabled` | `false` turns the hook off for the project. |

A check counts only when its tool result was not an error, which for Bash means exit status 0.

## Contribute

`python docs/make_charts.py` reruns the example and rebuilds the figure in `docs/`. Run `python -m unittest discover -s tests -v`. The tests drive the hook with synthetic transcripts in the format Claude Code writes. Use `claude plugin validate .` to check the marketplace metadata.

MIT licensed.
