# Research tools and numerical claims

Apply the [evidence contract](../evidence.md) and [documentation standard](../../AGENTS.md#one-documentation-standard). This guide specifies how to introduce research capabilities. The current review plugin resolves citations. It cannot establish scientific validity.

## Where code belongs

| Concern | Owner |
|---|---|
| Portable records, typed relationships, exact source versions | Domain library such as `continuum/libs/projects/` |
| Estimators, splitters, calibration, diagnostics, uncertainty, multiplicity and the statistical guarantee harness | One `continuum/libs/statistics/` package. Keep AFML methods here too. Group related files internally when useful. Share primitives by their assumptions. |
| Which test is permitted, study versions, access, execution budget, result admission | Application service for the study or experiment |
| Prompts and model contracts | Versioned plugin with its own examples and evaluation cases. Follow [runtime prompts](../../AGENTS.md#runtime-prompts). |
| SQL and artifact references | Feature repository using [shared persistence](persistence.md) |
| Human explanation, exact values and figures | Client consuming the pinned result |

A statistical method accepts explicit inputs and returns typed results without opening files, contacting services or importing the application. Keep method-specific assumptions with the method. For instance, an interval-overlap splitter needs timestamps for both ends of every sample. It must flag missing endpoints. Applying it to unrelated observations by default would change the study.

## What must travel with a result

1. **Question.** State the decision, target population, sampling unit, measurement time, outcome, direction, units and smallest meaningful effect. Identify the closest rival, shared budget and evidence that would reverse the decision.
2. **Design.** Pin inputs, dependencies, splits, seeds, preprocessing, code and environment. Record what was visible at each decision time. Fix the comparison family, allowed looks, primary metric and inference method before inspecting outcomes. Preserve amendments and earlier exposures.
3. **Guarantee.** Give the quantity estimated, interval or bound, confidence level, assumptions, selection rule and operating range. Report each assumption as supported, violated or unknown with reasons. If the requested guarantee is unsupported, return that status with a reason. Separate descriptive results from confirmatory claims.
4. **Verification.** Supply a hand calculation or independent implementation, known null and positive cases, a deliberately violated assumption and failure behavior. For simulation, specify repetitions, seeds, Monte Carlo uncertainty and pass criteria in advance. Obtain independent review of the exact code and method for the claimed scope.
5. **History.** Preserve attempts, failures, reviewer exposure, objections, alternative claims and unresolved steps. Mark affected downstream decisions for review when inputs change. Retain prior revisions. A resolved reference and a justified inference are separate findings.

**Example.** Three paired differences of 2, −1 and 2 seconds have mean 1 second. A chart and a point estimate can report that observation. If the three rows share an unrecorded sampling unit, a request for an independent-sample confidence interval must explain the missing basis. Test the positive arithmetic and the unsupported inference separately.

## Figures

Choose a figure when it clarifies a comparison, change or uncertainty. Use paired differences for matched runs, a curve for ordered settings and a calibration plot with bin counts for calibrated predictions. A single decision can stay text.

Every figure must reference an immutable result version. Keep the exact table, units, denominator, exclusions and method available beside it. Label intervals by meaning. Show missing observations as missing. Never invent a band or smooth over a failed run. Test that chart, table and export agree after restart and that an older draft retains the figure it cited.

## Reviews and automation

Use typed claims, objections and explicit reviewer decisions. Keep premise, inference and conclusion distinct. A linked counterclaim retains its own evidence. No inference engine or aggregate quality score is required to record disagreement. A text match, an agreement between models or an empty objection list cannot authorize promotion. Review manually until a separate evaluation demonstrates dependable performance for a defined decision and population.
