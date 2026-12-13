# Evidence contract for coding agents

Use this specification to build and test the workflow. The [local project store](../continuum/libs/projects/README.md) persists cited claims and objections. The broader evidence store, runner and controller below remain design targets. Reserve Markdown under `docs/` for agents building the repository. Never load it into a worker prompt.

The local store identifies each claim by project ID and claim ID. Each objection names a claim in that project and one part of its argument. Preserve the original claim and its ordered passages when adding new observations. Record the objection’s own passages and, if present, link a separate counterclaim in this project by ID. An empty list of objections means only that nobody has recorded one here. Never interpret it as approval or a completed search for contrary evidence. The review plugin's source aliases remain local to one packet.

## Ownership

| Component | Responsibility |
|---|---|
| Jinja template | Put rules shared by all evidence reviewers outside role branches. Ask for support, contradictions and gaps. Scope task instructions to the role. |
| Review packet | Supply the question and authorized passages as separate data. Resolve source names within that packet. Name resolution alone cannot establish support. |
| Runner | Bind each response to its original attempt, specification and packet version. Check permissions before each action. Reject a stale or mismatched response. |
| Evidence store | Assign stable keys. Save each observation and its links together before advancing. Preserve the record if indexing fails. |
| Stage controller | Enforce prerequisites, retain disagreements and route missing evidence to an unresolved state. A reviewer cannot grant approval by returning a finding. |

## Persistence

| Record | Minimum information |
|---|---|
| Source | Canonical link or identifier, version, location, access status, digest when available |
| Claim version | Question, decision, mechanism, scope, assumptions, predictions, competing explanations and earlier objections |
| Evidence link | Origin, target version, relation, reason, observer and time |
| Attempt | Assignment, input versions, allowed actions, start and end, outcome, cost and deviations |
| Decision | Criterion, judgment, supporting and conflicting evidence, reviewer exposure, uncertainty and reopening condition |

Store the retrieval time and a short interpretation with each source observation. Keep a reference by default. Retain a permitted snapshot when recovery requires one. A citation between sources and a link from evidence to a claim have different meanings. Preserve original proofs, results and failed attempts.

## Transition checks

- Bind tasks to a private specification version. Apply revisions to future assignments and flag affected decisions. Revocations take effect immediately. A budget estimate never grants permission to spend.
- Compare each candidate with prior claims by decision, inputs, assumptions, mechanism and prediction. A reused source can support a distinct claim. Rewording alone does not justify a new claim. Record earlier objections and what changed.
- Route a universal claim to a counterexample check, a gain to a bound on available improvement, a data claim to an observability check and a novelty claim to the closest earlier results. Record the chosen check and its rationale.
- Pin the required reviews and independence constraints to the claim and specification versions. Queue each assignment separately. Worker capacity controls concurrency. A retry cannot satisfy another assignment. Record exposure to earlier verdicts.
- Wait for all required reviews. Keep missing reviews pending. Send disagreements to the reviewer who can resolve them with a source, argument or measurement. Record the resolution before promotion.
- Require a proof obligation or an experiment plan before testing. For proofs, preserve quantifiers, boundaries, reductions and the planned independent check. For experiments, freeze data and code versions, target population, sampling, dependence, missingness, timing, controls, metric, useful effect, precision, comparisons and stopping rule. Match information, timing and resource limits across alternatives. Require a control that can reveal an implementation error.
- Preserve amendments and prior looks. Flag changes informed by earlier evaluations. Require fresh evaluation for confirmation after those changes. Keep exclusions and the family of competing tests visible to the auditor. A missing outcome can bias selection even with one test.
- Check direction at handoffs and at the configured interval. Log departures and the action taken. Route process defects separately from adverse scientific results.

## Implementing published methods

Cite the source, edition and section. Derive the behavior from the method and state its assumptions. Write the code independently. Do not copy or translate book code. Check the implementation against hand calculations, boundary cases and an independent reference. Record where the method can fail.

## From findings to a paper

- Open a project only on the researcher's decision. Keep the selected claim version, supporting evidence and unresolved limitations. Link experiments, proof versions and optional formal checks to that project.
- Link manuscript claims and figures to exact result versions. Flag affected text when a result changes. Preserve past drafts and the evidence behind them.
- Keep mock reviews and scores separate from official feedback. Track the venue, deadlines, author approvals, submitted files, decisions, responses, revisions and final copy for each submission. Tracking a submission grants no authority to send it.

## Acceptance cases

| Exercise | Expected behavior |
|---|---|
| Send the same source name in two attempts with different passages | Each resolves only to its own passage. Replaying a completed response has no further effect. |
| Attach a valid citation that gives no outcome | Name resolution succeeds. The lack of support can still leave the claim open. |
| Restart after saving a finding but before indexing | Recover the finding and its original links. A retry cannot duplicate them. |
| Queue four required reviews on two workers, then replay a successful response | Run at most two at once. Advance only after all four distinct requirements are met and objections resolved. |
| Change a threshold after seeing a result | Keep the original comparison and exposure. Treat the amendment as a new version. |
| Revise a result after submission | Flag dependent text for review. Preserve the submitted version and its original evidence. |
| Compare two routing rules | Include abandoned, rejected and unresolved cases. Replay the defect and a valid case. Use unseen groups, fixed outcomes and costs for comparison. Keep the old rule if inconclusive. |

A targeted defect investigation cannot estimate prevalence on its own. Record the sampling design for a rate estimate, the assumptions behind any statistical guarantee and the scope of conclusions.
