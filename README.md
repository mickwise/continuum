# Continuum

Continuum is a research workspace in development. Its goal is to help researchers find questions, run studies, write papers and manage submissions and revisions. Each claim in a draft should lead back to the evidence, assumptions and decisions behind it.

## Try one review locally

The [review plugin](plugins/review/README.md) prepares a task and checks its citations. Run this example from the repository root with [uv](https://docs.astral.sh/uv/) in a Bash or Zsh shell. The first run may download Python and its dependencies. The example makes no model call.

```sh
uv run --no-project --python 3.13 --with jinja2==3.1.6 --with pydantic==2.14.4 python - <<'PY'
from plugins.review.contract import Finding, Packet, Source

note = Source(name="trial-log", passage="The trial started at noon.")
packet = Packet(role="audit", question="Did the trial finish?", sources=[note])
print(packet.instructions())

finding = Finding(reason="There is no end time.", sources=["trial-log"])
print(packet.resolve(finding)[0].passage)
PY
```

The example supplies a finding by hand. You should see the audit instructions followed by the original passage. Change the cited name to `other-log` and the lookup raises `ValueError`.

## What the plugin checks

- **Instructions** · The selected role chooses a trusted Jinja template branch. Send the question and passages separately as task data. Keep the response tied to its original packet.
- **References** · A packet requires distinct source names. The resolver rejects unknown or repeated citations. An empty list can report a gap.
- **Limits** · A valid citation can still lead to a wrong conclusion. The log above establishes a start time. It says nothing about completion. The plugin cannot verify the source, prevent every misleading instruction in a passage or guarantee statistical validity.

## Planned workflow

The runner will assign tasks, the store will preserve versions and evidence, and the stage controller will check prerequisites. Scheduling, experiment controls and the writing workspace are planned.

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
