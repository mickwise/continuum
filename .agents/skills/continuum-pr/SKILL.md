---
name: continuum-pr
description: Prepare small Continuum pull requests and handle applicable Devin Review findings through architecture review, real regression testing, resolution and a clean review of the current head. Use for Continuum PR creation, updates or review follow-up.
---

# Continuum pull requests

Read the [development contract](../../../AGENTS.md). Apply it to code, tests and documentation. Use the existing authorization for the repository, messages and review service. If a required action would exceed that scope, finish local work and report the exact outstanding action. Never merge on the strength of a clean review.

## Answer every reviewer

Read the conversation, top-level reviews and each inline thread on every update, including comments on obsolete lines. Apply the same triage and verification to human and automated feedback. Reply to each question or request in its original thread after checking for earlier replies. For a top-level comment, reference its link in the conversation. Give the decision, evidence and relevant revision. Leave disputed judgments open. Verify each reply and resolve each addressed inline thread, including human comments on obsolete lines. Before requesting another review, reread the thread list and account for any open item.

## Prepare the PR

1. Confirm the repository, base, head, existing PR and working changes. Choose the relevant [development guides](../../../AGENTS.md#read-before-editing) and apply the [verification checklist](../../../docs/development/verification.md). Preserve unrelated edits. Split unrelated responsibilities into small PRs that can each be understood and tested. Note dependencies and behavior changes. Audit the diff and commit history for private material.
2. Read all repository documentation, including the root and component READMEs, agent instructions, skills, guides, contracts, diagrams, API docstrings, doctests and PR template. Compare it with the full change against the base. List each affected document and what must change before editing.
3. Update every affected document in the same PR. Update the [root README](../../../README.md) when the change affects what people can do, setup, usage, examples, guarantees, limits or stated plans. Keep planned features distinct from available ones. Leave accurate text alone. Verify changed examples, links and claims against the implementation.
4. Check production code for missing callers, test-only paths, redundant adapters and feature logic at the app root. Confirm framework registrations and installed entry points before removing apparently unused code. Run focused and applicable full checks. Use the [PR template](../../../.github/pull_request_template.md). Replace all prompts. Lead with the effect and reason. In **Documentation**, list affected paths and what changed, or briefly explain why no update is needed. Repeat the documentation check and refresh that entry whenever the diff changes. Give measured results, the scope of any statistical guarantee or why none applies, and the main limitation. Keep each entry to one line when possible. After pushing, read the remote head SHA.
5. Check the **entire PR diff against its base** at each revision. If the PR changes only documentation, including contributor guides, PR instructions and diagrams, **do not request Devin Review**. Verify links, examples and the documented behavior as applicable. Report the checked revision, results and limits. Do not wait for a Devin status. Address any existing findings without requesting another review. Recheck the scope when the diff changes.

## PRs with code or behavior changes

Apply this section and the review loop below when any change affects software behavior, including tests, runtime templates, configuration or workflows. A documentation-only follow-up commit on a mixed PR does not exempt it.

1. When opening or updating the PR, request [Devin Review](https://docs.devin.ai/work-with-devin/devin-review) with a fresh PR conversation comment containing exactly `/devin review`. If an equivalent review is already running or complete for that head, use it. Never duplicate requests or delegate a fix to Devin.
2. Verify that Devin accepted the review and finished for the correct revision. Reconcile the review result, summaries, inline findings and all pages of unresolved and outdated threads. Distinguish incidental status messages from findings. Preserve a local checklist keyed by PR, comment ID and reviewed SHA. A missing review, permissions issue or silent bot is an unresolved check.

## For every finding

1. Read the full thread and affected callers. State the violated invariant, expected result and smallest realistic failing input. **Review the architecture every time**, including likely false positives. Locate responsibility, check sibling paths and shared boundaries, and ask whether the API, ownership, data model or lifecycle makes this mistake easy. Prefer a fix at the cause. Avoid a special case that merely satisfies the example. Track larger out-of-scope redesign separately and leave any unsolved defect open.
2. Before changing production behavior, write and run a focused regression test on the reported revision. Use real code and data flow. Exercise actual persistence, parsing, scheduling or scoring as relevant. A local fixture can stand in for an external service only at its boundary. Use an independently derived expected result. Verify the implicated branch ran and a known bad input or controlled mutation can make the check fail. Keep probes separate from unrelated work. Map each duplicate finding to its own scenario and evidence.
3. **Passes unchanged.** Verify the exact preconditions, input types, affected runtimes and sensitivity. A pass on a different runtime cannot refute the report. If that refutes the report, reply briefly on that thread with the tested behavior and why it holds, verify the reply, resolve that thread and remove only the temporary passing probe. Preserve pre-existing tests and tests that previously reproduced a defect. Check the resulting diff.
4. **Fails for the reported reason.** Keep the test. Fix the invariant, review adjacent cases, run that same test to green and run broader checks. Commit test and fix, push, then reply in the original thread with the cause, fix, short commit ID and test evidence. Resolve after verifying the fix and reply. A shared fix can cover several reports. Account for each thread separately.
5. **Inconclusive.** Setup failures, flakiness, wrong revisions, insensitive tests and incomplete reproductions prove nothing. Repair the test or environment and retry. For a design or prose issue test the underlying behavior or execute the documented procedure. Where no honest executable assertion exists, give concrete review evidence and leave disputed issues open for human judgment. Never invent a green test.
6. Re-fetch the head and thread state before posting, resolving or retrying. Avoid repeated replies after interrupted calls. Reply on the finding itself. If the finding is only in a summary, cite its permalink and record the disposition there. Never resolve unrelated comments or pretend a non-thread has a resolve button.

## Repeat for PRs that require Devin

Recheck the full diff first. If the PR now contains only documentation, use the documentation path above. Otherwise, after every pushed fix, repeat the review request for the new SHA and process all remaining and fresh findings. If a round produced only refuted findings, verify the completed analysis still covers the current SHA and re-fetch for new comments. With no code change, avoid a redundant identical review. A newer SHA always requires a current review. Continue while findings remain. If an identical issue recurs, reopen the architectural analysis and check the reproducer. Escalate unresolved disagreements or unavailable permissions to the owner instead of looping on identical messages.

Finish only when the latest head has a completed review, every Devin finding has evidence and a disposition, no unresolved or new Devin findings remain, and applicable checks pass. Report the PR link, reviewed SHA, tests retained or removed, checks and residual limitations. If blocked, state what remains unverified.
