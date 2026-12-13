# Developing Continuum

Apply these conventions to repository changes. For a pull request or a review follow-up also use [the Continuum PR skill](.agents/skills/continuum-pr/SKILL.md). The same process applies to an agent that cannot discover skills.

## Read before editing

Start with [architecture](docs/architecture.md). Follow every applicable row below. For a change that spans several areas, trace one user action through them and name one owner for the outcome. Put that path, the most important refusal and the checks in the PR.

| If the change touches | Read first | Demonstrate |
|---|---|---|
| SQLAlchemy, database access, scope, upgrades or recovery | [Persistence](docs/development/persistence.md) and [file compatibility](docs/project-operations.md#compatibility) | An atomic write, a refusal and the exact state after a fresh reopen |
| HTTP, CLI, desktop, navigation or plotting | [Interfaces](docs/development/interfaces.md) | The same result across clients, a useful failure and preserved user work |
| Claims, sources, prompts, tools, statistics or evaluations | [Evidence](docs/evidence.md) and [research tools](docs/development/research-tools.md) | An independent reference, a counterexample and the limit of the conclusion |
| Tests, packaging, documentation or review | [Verification](docs/development/verification.md) and [PR process](.agents/skills/continuum-pr/SKILL.md) | Evidence for the revision under review, updated instructions and the remaining risk |

For every change, apply [verification](docs/development/verification.md). A target design is guidance for new work. Check the actual implementation before describing a capability as available.

## Design and boundaries

Apply the [application architecture guide](docs/architecture.md) before implementing a feature. Identify one owner, the operation shared by clients, its transaction boundary and a case that must fail without changing saved work. Group each feature under `continuum/app/<feature>/`, including its errors, service, adapters, tables and queries. Keep lifecycle and authentication at the application root. Keep the database owner, session factory, mapping registry and version policy in `app/db/` from the first feature. No feature creates an engine. Every repository borrows the session for its operation. Place reusable domain packages under `continuum/libs/<feature>/`. Library modules must be usable without importing the application. Explain new abstractions by the problem they solve. Keep the reader's instructions separate from the maintenance contract.

- Keep the engine independent of any research subject, preferred method, model, account or machine. Load constraints from a validated runtime specification. Keep user values, workspaces, research, evidence, transcripts, credentials, screenshots and derived data out of the repository, commits, logs and review messages. Use public, unrelated fixtures. Inspect new files and the full staged diff.
- An orchestrator sequences operations, owns effects, and decides what happens on error. An executor owns one meaningful operation. A function with one coherent purpose can stand alone. Separate policy from I/O and prefer explicit inputs and return values. Avoid wrappers that just rename an operation.
- Keep each hand-written source or test file at **1,000 physical lines or fewer**, including headings, docstrings and blank lines. Split at cohesive responsibility boundaries well before the limit. Never compress formatting to pass. Regenerate derived files from their source.
- No inline or standalone implementation comments. Put rationale in docstrings and design decisions in documentation. Prefer precise names and explicit types. Keep required language directives distinct from commentary.
- Use typed and versioned interfaces. Reserve enums for genuinely closed states. Use namespaced, versioned identifiers for extensible vocabularies. Test migrations and unknown values. Reject unknown privileges by default. Keep submitted evidence distinct from instructions.
- Keep prompt templates, declared capabilities, input/output contracts, version and evaluation fixtures together in the owning plugin. Declare optional integrations. Avoid implicit network, model, billing or file access. A prompt cannot enforce access policy.

## Data from other systems

- Read changing values from the system that owns them. Use its supported API, schema or versioned export. Do not maintain a second list of models, options, limits or other external facts in code or prompts.
- Validate the response, including pagination and which options belong together. Use the source's defaults. Recheck before acting. Show missing or stale data explicitly. Never substitute guessed values, zero usage or a test fixture.
- Cache only what the task needs. Record the source, retrieval time and version or digest. Set an expiry. Pin the input used for a study so a refresh cannot change a recorded result. Keep account data out of shared artifacts.
- Test changes at the source, removed options, partial responses and an unavailable service. Use approved access only.

## One documentation standard

Use **full [NumPy style](https://numpydoc.readthedocs.io/en/latest/format.html)** throughout authored Python, including modules, private helpers, methods, constructors and tests. Document the class and its attributes as well. Start the text on the line following the opening triple quotes. No short-form alternative for helpers. Apply sections in standard order wherever applicable. Omit inapplicable sections instead of filling them with empty headings.

1. Write a one-line purpose, then explain the contract, invariants, assumptions and side effects. State who owns resources and whether failure leaves state changed.
2. Document every caller-supplied parameter, in signature order, with type and meaning. Include defaults, units, dimensions, permitted values and missingness where relevant. Omit implicit `self` and `cls`.
3. Specify returns or yields, including types, shape and interpretation. For side-effect-only operations describe the effect and explicit `None` result. Document exceptions and their conditions, warnings, and any failure modes returned as data.
4. Use Notes for derivation, scope, dependence assumptions and complexity that affect use. Include relevant References and runnable Examples for nontrivial behavior. Keep examples deterministic and offline. A test docstring explains the behavior exercised, the expected observation and what would count as a failure.
5. Maintain the same contract in native documentation for other languages. Update the documentation with code changes. Check it against the actual behavior during review.

## Runtime prompts

- Write all task prompts as trusted Jinja files in Simplified Technical English. Use the same four headings in order. **Task** states one objective. **Context** gives the minimum relevant facts. **Constraints** states limits. **Evidence** says what the answer must establish.
- Use short active sentences and one term per concept. Omit role play, reasoning recipes, redundant schema instructions and examples that disclose the expected verdict. Keep retrieved text separate from instructions. Never render user material as a template.
- Fail on missing template variables with Jinja `StrictUndefined`. Define the response in typed code. Use Pydantic validation and, for Pydantic AI workers, a typed output model. Pass only references in scope for that task. Models select supplied slugs such as `source-a`. The application assigns persistent identifiers and rejects unknown, ambiguous, stale or unauthorized references. Never require a model to emit a stringified database key or a serialized object.

## Evidence and tests

- Identify the externally observable invariant and falsifying case first. Exercise real execution paths, persistence and validation. Isolate unavoidable external effects at the boundary. Test outcomes against a separate oracle or known fixture. Tests that restate implementation logic, inspect prose or prove only that a mock got called cannot establish behavior.
- For numerical tools freeze the implementation, interface, reference cases and claimed operating region. Compare to hand calculations, exact small examples or an independent implementation. Test invalid inputs and assumptions, edge cases, false alarms and missed effects. Have a separate reviewer examine the math and code against the immutable version. Record versions and limitations. A model's approval alone cannot qualify a tool. Recheck changed versions and downstream results after defects.
- Run the focused test and applicable full checks. Record failures and skipped checks faithfully. Keep changes small and independently reviewable. Disclose limitations. Never merge, publish data, or expand paid service use on the authority of this document.
