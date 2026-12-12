# Continuum

Continuum is a research workspace in development. Its goal is to help researchers find questions, run studies, write papers and manage submissions and revisions. Each claim in a draft should lead back to the evidence, assumptions and decisions behind it.

**Available today** · The review plugin prepares role instructions and checks citation names. The workflow below is the design for the full application.

## Research lifecycle

```mermaid
flowchart TD
    S[Explore new sources and previous findings] --> C[Compare a claim with prior work and alternatives]
    C --> K{Does it survive the first check?}
    K -->|Yes| W[Run outstanding reviews]
    K -->|No or unclear| H[Record the objection or missing evidence]
    W --> J{Review outcome}
    J -->|Pending| W
    J -->|Blocked or inconclusive| H
    J -->|Requirements met| F[Freeze a test plan or proof obligation]
    F --> T[Run a pilot or check a proof]
    T --> P{Does the evidence justify a project?}
    P -->|No or unclear| H
    H -. New evidence .-> C
    P -->|Yes| O[Recommend a project]
    O -->|Researcher selects project| R[Conduct the study and record results]
    R --> D[Write the paper and link claims to evidence]
    D --> V[Review and revise the manuscript]
    V -->|More work needed| R
    V -->|Author approval| A[Track the submission and decision]
    A -->|Revision or resubmission| V
    A -->|Withdrawn or declined| Z[Archive the submission]
    A -->|Accepted| B[Prepare the final manuscript]
```

The project specifies which reviews a claim needs. For example, it can require a prior-work search, a counterexample or a statistical audit. Worker capacity determines how many tasks run at once.

The [evidence contract](docs/evidence.md) describes how to implement and test these transitions. Keep project specifications, records and drafts private.
