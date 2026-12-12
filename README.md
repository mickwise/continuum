# Continuum

Continuum is a workflow for finding and testing research ideas. It tracks which evidence changed a decision, which assumptions still need a test, and why a rejected idea might be worth revisiting.

This is a design and a manual protocol. Start with a private research specification and a record you control. The protocol does not require a model service.

## Follow one claim

```mermaid
flowchart TD
    E[External observations and new sources] --> S[Explore a problem]
    G[Previous results and unresolved questions] --> S
    S --> C[Compare a specific claim with prior work and alternatives]
    C --> Q[Choose the cheapest check that could change the decision]
    Q --> A[Check originality and assumptions]
    Q --> B[Try a counterexample or a competing method]
    A --> T{Enough evidence for a test?}
    B --> T
    T -->|Yes| F[Freeze a comparison or proof obligation]
    T -->|Unclear| U[Keep the missing evidence visible]
    T -->|No| H[Record the scope of the failure]
    F --> R[Run the test or complete the proof]
    R --> V[Audit the implementation and assumptions]
    V --> P{Does the evidence meet the specification?}
    P -->|Yes| D[Recommend with explicit limits]
    P -->|Unclear| U
    P -->|No| H
    H --> G
    U --> G
```

### Define success

Separate required criteria from preferences. Specify who makes the decision, the minimum useful change, acceptable evidence, time, resources and tool permissions. A cost estimate can trigger a warning. Only explicit permission authorizes spending. Keep the subject, private records and completed specifications outside this repository.

Pin each task to one specification version. Apply changes to future assignments. Recheck pending tasks and flag earlier decisions affected by the change. Preserve earlier results against the original requirements. Permission withdrawals take effect immediately.

### Discover and compare

Start from a documented failure, two results that disagree under comparable assumptions, a mathematical obstruction, or a useful method from another field. Treat a practitioner report as a lead until verified. Search beyond the existing record. An empty region of the graph can reflect missing coverage.

Capture sources, parent ideas and objections when discovered. A source may inform several claims. Compare actions, inputs, assumptions, mechanisms and predicted outcomes. Count a change as a new claim only if something observable could distinguish it. Save other observations for later use.

Check older and newer work, equivalents, stronger results and combinations. Read the exact statements. Check linked code and revisions where a discrepancy could change the verdict. Record gaps in access.

### Choose a check

| Vulnerable premise | First useful question |
|---|---|
| A universal statement | Does a valid boundary case contradict it? |
| A claimed improvement | Would even perfect information change the decision enough? |
| A data-dependent claim | Can the outcome be observed with the available information and timing? |
| A priority claim | Does an earlier result imply it under the same assumptions? |

Ask separate reviewers to challenge originality and the simplest serious alternative. Hide earlier verdicts where possible. Record exposure. Reconcile disagreements with a source, an argument or a measurement. Preserve the problem when only a particular method fails.

Use the [evidence protocol](docs/evidence.md) before making a recommendation. Recheck direction at handoffs and at a configured interval during a long run. Record departures and redirect work. No number of processed claims establishes that a project is worth starting.
