<!-- traceforge:header:start -->
<p align="center"><img src=".github/assets/banner.svg" alt="ProofGate: Stops Claude Code from claiming tests pass or a bug is fixed unless a check ran after the last edit and succeeded." width="100%"></p>

<p align="center">
  <a href="https://github.com/traceforge-lab/proof-gate/actions/workflows/ci.yml"><img src="https://github.com/traceforge-lab/proof-gate/actions/workflows/ci.yml/badge.svg" alt="CI"></a>
  <a href="LICENSE"><img src="https://img.shields.io/badge/license-MIT-blue" alt="License: MIT"></a>
  <img src="https://img.shields.io/badge/Python-3-3776AB?logo=python&logoColor=white" alt="Python 3">
  <a href="#install"><img src="https://img.shields.io/badge/Claude%20Code-plugin-D97757?logo=claude&logoColor=white" alt="Claude Code plugin"></a>
</p>

<p align="center"><a href="#how-it-works">How it works</a> · <a href="#install">Install</a> · <a href="#configure">Configure</a> · <a href="#support">Support</a></p>
<!-- traceforge:header:end -->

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

<!-- traceforge:footer:start -->

## Project layout

| Path | Contents |
| --- | --- |
| [`.claude-plugin/`](.claude-plugin) | Claude Code marketplace manifest |
| [`.github/`](.github) | CI workflows, issue and pull request templates |
| [`docs/`](docs) | Guides, README figures and the script that rebuilds them |
| [`plugins/proof-gate/`](plugins/proof-gate) | Claude Code plugin: manifest, hooks, and its README |
| [`tests/`](tests) | Test suite |

## Support

Questions, bugs and ideas are welcome in English or Portuguese.

- 🐞 [Report a bug or request a feature](https://github.com/traceforge-lab/proof-gate/issues/new/choose)
- 🤝 [Contributing guide](CONTRIBUTING.md) · [Code of conduct](CODE_OF_CONDUCT.md)
- 🔒 [Security policy](SECURITY.md). Report vulnerabilities privately; never in a public issue.

## More from TraceForge Lab

| Project | What it does |
| --- | --- |
| [**VerifyStamp**](https://github.com/traceforge-lab/verify-stamp) | Shows which verification results still apply to the code in your Git worktree, and marks the rest stale. |
| [**SourceLedger**](https://github.com/traceforge-lab/source-ledger) | Keeps each claim tied to its source file, page and excerpt, and lists the claims to review when a source changes. |
| [**ThreadRelay**](https://github.com/traceforge-lab/threadrelay) | Recover past project decisions in Claude Code from the conversations you choose, with sources. Local-only. |
| [**KeyboardRoutes**](https://github.com/traceforge-lab/keyboard-routes) | Replays keyboard-only routes through menus, dialogs and forms, and keeps the focus trail that reproduces each regression. |
| [**LocaleFrame**](https://github.com/traceforge-lab/locale-frame) | Finds translated text that is clipped or overflows on screen and traces it back to its translation key. |

→ [All TraceForge Lab projects](https://github.com/traceforge-lab)

## License

Released under the [MIT](LICENSE) license.

---

<p align="center"><sub>Maintained by <a href="https://github.com/traceforge-lab">TraceForge Lab</a> · ProofGate</sub></p>
<!-- traceforge:footer:end -->
