# Continuum

Continuum is a research workspace in development. Its goal is to let a reader trace a claim in a paper back to the question, test, evidence and decisions that shaped it.

## What works today

**[Create a local research project](continuum/project/README.md)** and record a claim with the exact passage you used. When a later experiment raises an objection, attach its evidence to the premise, inference or conclusion. Reopen the SQLite file to read both accounts. You decide whether the objection holds.

From the repository root with Python 3.13 in a virtual environment, try this in Bash or Zsh.

```sh
python -m pip install .
project_dir="$(mktemp -d)"
python -m continuum.project create "$project_dir/notes.sqlite3" "Trial timing"
python -m continuum.project show "$project_dir/notes.sqlite3"
```

The [walkthrough](continuum/project/README.md) adds evidence and an objection to that project. Use a permanent private directory for work you want to keep. After an interrupted write, try read-only `show` first. If SQLite needs to roll back a transaction, follow the [recovery steps](continuum/project/README.md#recover-an-interrupted-write).

The [review plugin](plugins/review/README.md) prepares instructions for a reviewer and checks citations against the passages you supply. You choose a review task, give each passage a short name and submit a finding with its citations.

Suppose a trial log records a start time. Can you cite it to say the trial finished?

- **The plugin checks the reference.** It returns the supplied passage and rejects unknown or repeated names.
- **The reviewer checks the conclusion.** A start time leaves completion unknown. A valid reference alone cannot establish accuracy, originality or statistical validity.

The plugin runs locally. It does not call a model or run a study.

<details>
<summary>Try the citation check locally</summary>

Run this example from the repository root with [uv](https://docs.astral.sh/uv/) in Bash or Zsh. The first run may download Python and its dependencies.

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

The example supplies a finding by hand. You should see the audit instructions followed by the original passage. Change only the name in `Finding` to `other-log` and the lookup raises `ValueError`.

</details>

## Planned workflow

1. **Explore.** Compare a question with prior work and alternative explanations. Record what would rule the idea out.
2. **Test.** Set the review requirements for each claim. Fix the comparison or proof obligation before the pilot. Keep failed attempts and open questions.
3. **Write.** Choose a project, conduct the study and link claims in each manuscript version to the results that support them.
4. **Submit.** Track reviews, author responses, revisions and decisions for each venue. Authors control submission.

<details>
<summary>How the stages connect</summary>

A task queue will schedule the required reviews as workers become available. A controller will check prerequisites before a claim moves forward. A versioned store will preserve the evidence behind each decision.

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

</details>

Keep research records, project settings and drafts private.

[Contributor and agent instructions](AGENTS.md) · [Evidence contract](docs/evidence.md)
