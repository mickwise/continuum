# How to structure a Continuum change

Follow a [project](../continuum/libs/projects/README.md) from [project routes](../continuum/app/projects/routes.py) or [CLI](../continuum/app/projects/cli.py) through the [application service](../continuum/app/projects/service.py) to [SQLAlchemy Core](../continuum/app/projects/db/schema.py). [Bootstrap](../continuum/app/bootstrap.py) builds the FastAPI app and owns startup and shutdown. The frontend is a client of this API and ships separately.

## Organize the application by feature

Keep only the package initializer, [authentication](../continuum/app/auth.py) and [application lifecycle](../continuum/app/bootstrap.py) directly under `continuum/app`. Put each resource in a plural package such as `app/projects/`. Keep its routes, CLI, transport, input parsing, [errors](../continuum/app/projects/errors.py), service, table definitions and queries together. Add only the files the feature needs. The package exports the service and its context manager for Python clients. A new feature can add its own router without inheriting another feature's error policy.

Put reusable code in `continuum/libs/<feature>/` and use matching names where a feature has a corresponding domain library. Reusable methods can serve many features. For example, AFML methods belong inside a single statistics library. See [research tools](development/research-tools.md). Imports flow from the application to the library. The [project records](../continuum/libs/projects/models.py) validate a detached history with Pydantic alone. They import neither FastAPI nor SQLAlchemy. The [launcher](../continuum/app/projects/__main__.py) for `python -m continuum.app.projects` belongs to the application alongside the CLI. Only extract shared behavior when there are real consumers with the same contract.

## One workspace, one database owner

**Current file format.** The [project engine module](../continuum/app/projects/db/engine.py) provides read-only and write access to the same SQLite file. The [schema](../continuum/app/projects/db/schema.py) restricts that file to one project. The [operator guide](project-operations.md) describes the supported clients. This implementation does not yet provide a shared workspace.

**Target for a second persistent feature.** Move the existing database lifetime into `app/db/`. Bootstrap creates the owner once for the configured workspace. Share one metadata registry and one ordered migration history. Add each feature's tables and repository to that feature. No per-feature engine factories. The [persistence guide](development/persistence.md) defines scopes, compatibility and migration tests.

```text
continuum/
  app/
    bootstrap.py          construct the app, configure resources, register routers
    auth.py               shared access checks
    db/                   database lifetime, metadata, migrations
    projects/             service, errors, routes, CLI, db/schema and db/repository
    experiments/          study policy, run records and their queries
  libs/
    projects/             portable records and validation
    statistics/           estimators, checks and AFML methods
```

Choose the owner by what can change independently. A new estimator belongs in the library. A rule about when a result may advance belongs in the service. A SQL constraint belongs with its tables. A response code belongs in the adapter. The [interface guide](development/interfaces.md) follows one request across these boundaries. Use [verification](development/verification.md) to check each public path.

## Trace a user action first

Before editing, name the user action, which existing component owns it, the invariant a bad input could break, and what must remain unchanged on failure. Sketch the shortest path through the system. Give one owner responsibility for implementing and testing the whole behavior. Separate work when it has its own acceptance test and can ship independently.

```mermaid
flowchart TD
    UI[Frontend] --> HTTP[FastAPI routes]
    HTTP --> S[Application service]
    CLI[Command line] --> S
    S --> D[Domain records and reusable tools]
    S --> R[Persistence operations]
    R --> M[SQLAlchemy tables and indexes]
    M --> DB[(Project database)]
    B[Application bootstrap] -. registers .-> HTTP
    B -. lifespan .-> F[open_project]
    CLI -. command lifetime .-> F
    F -. supplies transaction factory .-> S
```

| Boundary | Responsibility | Review question |
|---|---|---|
| Domain and libraries | Typed values, scientific algorithms, evidence relations and pure validation. Keep transport and database dependencies outside these libraries. | Can a test use the operation without booting a server, parsing arguments or opening a database? |
| Application service | One named operation per user intent. Apply policy, choose the transaction scope, coordinate persistence and return typed results. | Can both clients use this exact implementation? |
| Database | Declare SQLAlchemy tables or ORM mappings, foreign keys, indexes and migrations. Accept a borrowed connection or session for each query. | Does a failed operation leave the entire prior state intact? |
| HTTP and CLI | Parse, authorize at the entry boundary, call the service and map typed failures into useful responses. Preserve cause internally and keep private inputs out of responses and logs. | Do both clients apply the same business rules? |
| Bootstrap | Build resources from trusted configuration. Inject them into the service and release them on shutdown. | Can importing a library create files, start a server or contact a provider? |

Use a [router](https://fastapi.tiangolo.com/tutorial/bigger-applications/) per resource. Each handler calls one service operation. Bootstrap registers the router and app-wide access checks. The [project dependency](../continuum/app/projects/transport.py) translates project failures within those routes. A failure in another feature must never be reported as a project error. The [lifespan](https://fastapi.tiangolo.com/advanced/events/) opens the service and disposes its engines. The CLI uses the same service factory for one invocation. Opening the service creates no records.

Keep shared sample requests, process setup and response checks in [test support](../tests/project_support.py). Never import fixtures from another test module. Keep assertions specific to an interface in its own tests. Use descriptive names and document the contract in docstrings. Avoid inline code comments.

For example, a command and an HTTP endpoint that add an objection should both call one service operation. The operation records the target claim, challenged step, reason and cited evidence atomically. A missing target must leave no orphaned links. An objection can dispute a premise without asserting a competing theory. When it offers a counterclaim, link the independently identifiable claim and preserve its evidence. The [compatibility contract](project-operations.md#compatibility) covers both legacy inputs and current records.

## Scope resources to the work

- In a long-lived process, construct a [SQLAlchemy engine](https://docs.sqlalchemy.org/en/20/core/engines.html) per database configuration. Keep read-only inspection distinct from operations with write access. Dispose of application-owned resources on shutdown. A one-shot command can own its resources for that invocation. Use [FastAPI lifespan](https://fastapi.tiangolo.com/advanced/events/) for a server.
- Start a short transaction when the operation needs consistent state. Pass the same Core connection or ORM session through related writes. The service owns commit or rollback. Repositories must leave that decision to the caller. Never share a mutable [Session across concurrent requests](https://docs.sqlalchemy.org/en/20/orm/session_basics.html#is-the-session-thread-safe-is-asyncsession-safe-to-share-in-concurrent-tasks). SQLAlchemy Core works without an ORM session.
- Keep user input, network requests, model calls and long computations outside database locks. Recheck the expected version inside the write transaction. For SQLite read-modify-write operations, justify early write reservation and bound contention. Report a conflict clearly. Verify committed identity before retrying after a lost response. Preserve explicit recovery for interrupted writes.
- Make the database authoritative for persisted uniqueness and references at their intended scope. A duplicate field in raw JSON must be rejected before decoding loses it. A repeated project name can be legitimate. A duplicate record ID must fail atomically. A detached snapshot still needs independent integrity validation.

## Keep the implementation proportionate

Choose a maintained library, structured parser or native facility before adding a custom alternative. Reuse existing operations. Add an abstraction when it separates a real policy, lifetime, or independently replaceable dependency. Avoid parallel validators, speculative CRUD operations and one class per verb. A [package entry point](https://docs.python.org/3/library/__main__.html#main-py-in-python-packages) should delegate to the CLI. Name errors by what the caller can do next.

Write down the dominant read and write shapes. Choose keys and indexes for actual filters, joins and ordering. Check query plans on representative data, including the cost of writes. Bound memory, avoid repeated full-history scans, and preserve source text exactly when normalizing search keys.

## What to show in review

1. Trace a real success and a refusal through the public entry point. Prove rollback and reopen with the actual database. When relevant, test independent writers, schema changes, interrupted commits and recovery.
2. State why each boundary exists and what code was reused or removed. Split independently shippable behavior from infrastructure changes. A small change can justify its design in one sentence.
3. Trace every new public entry point, framework callback and application helper to a real caller. Remove unreachable handling and speculative adapters. Keep test-only setup in tests. Check the installed package as well as the source tree.
4. Write the human guide around the task, expected outcome, limits and recovery. Move extended code and implementation detail to a maintainer guide. Document API contracts and examples in the [repository style](../AGENTS.md#one-documentation-standard). Check instructions against the installed package. Distinguish current behavior from proposals.
