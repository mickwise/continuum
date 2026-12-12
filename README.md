# Continuum

Continuum is a workflow for finding and testing research ideas. It tracks which evidence changed a decision, which assumptions still need a test, and why a rejected idea might be worth revisiting.

The diagram describes the intended workflow. The review plugin prepares instructions and checks citation names. Scheduling, storage and experiment controls are still design work.

## Claim lifecycle

```mermaid
flowchart TD
    E[External observations and new sources] --> S[Explore a problem]
    G[Previous results and unresolved questions] --> S
    S --> C[Compare a specific claim with prior work and alternatives]
    C --> Q[Run the cheapest check that could change the decision]
    Q --> K{Screen result}
    K -->|Survives| W[Request two reviews]
    W --> A[Check originality and assumptions]
    W --> B[Try a counterexample or a competing method]
    K -->|Unclear| U
    K -->|Fails| H
    A --> J[Reconcile both reviews]
    B --> J
    J --> T{Enough evidence for a test?}
    T -->|Yes| F[Freeze a comparison or proof obligation]
    T -->|Unclear| U[Keep the missing evidence visible]
    T -->|No| H[Record the scope of the failure]
    F --> R[Run the test or complete the proof]
    R --> V[Audit the implementation and assumptions]
    V --> P{Does the evidence meet the specification?}
    P -->|Yes| D[Recommend with explicit limits]
    P -->|Unclear| U
    P -->|No| H
    H -. New evidence .-> G
    U -. New evidence .-> G
```

For coding agents and contributors, the [evidence contract](docs/evidence.md) defines ownership, invariants and acceptance cases. Project specifications, records and results stay private.
