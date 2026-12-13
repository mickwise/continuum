# Verification and review

Start with [the guide index](../../AGENTS.md#read-before-editing). Use [the PR process](../../.agents/skills/continuum-pr/SKILL.md) for publication and review. Keep one owner accountable from the user action through its acceptance evidence.

## Before editing

- Describe one user-visible outcome and the smallest failure that would invalidate it. Name the current owner, existing path to reuse, public contract and unchanged state after refusal.
- Read the callers and related documentation. List affected guides, examples, diagrams and tests. Split work that has an independent outcome. Keep the migration and reader together when splitting would strand data.
- For a bug, demonstrate the failure on the reported revision with a focused check. For a new behavior, write the expected result independently. A setup error is inconclusive.

## Select evidence by the claim

| Claim | Minimum evidence |
|---|---|
| Library calculation | Independent answer, boundary and invalid cases. For inference, apply [research tool qualification](research-tools.md). |
| Persisted behavior | Read in a new process, compare exact records and order. Cause an intermediate failure. Verify the prior committed state with a different connection. |
| Shared client operation | Use a real CLI process and HTTP client in lifespan against the same temporary file. Cross-read success and refusal. Include access and error handling. |
| Desktop or browser | Exercise the actual controls, a narrow and large layout, keyboard focus, a refusal and a cold reopen. Check native packaging separately. |
| Migration or release | Try an older file and an empty start, version refusal, interrupted write and restore. Test an installed distribution from outside the checkout. |
| External integration | Validate changing options, incomplete pages, unavailable sources and stale responses with boundary fixtures. Disclose which live paths remain unverified. |
| Guide or diagram | Check relative links and anchors, trace statements to source and run the instructions that changed. Identify planned behavior. |

Share builders, process setup and small fixtures in test support such as [project support](../../tests/project_support.py). Keep scenario-specific expected outcomes local and legible. Avoid one test module importing another or a fixture that calculates the expected answer through production code. Keep tests organized by behavior, with the same documentation quality and file limit as production code.

## Reproduce the repository checks

In a clean Python 3.13 environment at the repository root, follow [CI](../../.github/workflows/ci.yml).

```sh
python -m pip install '.[test]'
python -m pytest -v --import-mode=importlib --doctest-modules
git diff --check
```

Confirm collection includes the changed scenarios. Exercise package launchers directly when collection skips them. For the current project CLI, run `python -m continuum.app.projects --help` outside the checkout, then follow the [project example](../project-operations.md#command-line) in a fresh temporary directory. Inspect new files as well as the tracked diff. Remove test-only artifacts after verification.

## Before requesting review

1. Follow every new production symbol to an actual user path or registered framework callback. Remove unused adapters and code reachable only from tests. Explain any compatibility path with an actual consumer.
2. Trace the failure back through [ownership and lifetime](../architecture.md). Check shared callers, data scope, privacy and rollback. Review changed names and examples against the installed package.
3. Fill in the [PR template](../../.github/pull_request_template.md) with the observable outcome, ownership, updated paths, measured results, skipped checks, statistical scope and principal risk. Never include private inputs.
4. Check all human and automated comments, including older lines. Reply on each original thread with the decision and evidence. Verify the reply and resolve each addressed conversation. Keep disagreements visible. Refresh the head, open threads and checks before another review. Follow the documentation-only exception in the PR process. The owner controls merging.
5. Compare the actual published file tree and behavior with the requested design. Check every PR checklist item against evidence from the final revision. Keep the PR in draft while any item is open. A passing suite alone cannot establish the intended architecture.
