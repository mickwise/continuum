# Persistence and recovery

Read [architecture](../architecture.md) and [file compatibility](../project-operations.md#compatibility). The server and CLI share the same workspace format.

## Ownership

| Lifetime | Owner | Contract |
|---|---|---|
| Server process or CLI invocation | Bootstrap or the CLI composition code | Resolve a trusted workspace, open the database owner once and dispose it at shutdown. Keep resource setup separate from creating records. |
| Workspace | [app/db/](../../continuum/app/db/database.py) | One authoritative database, one SQLAlchemy metadata registry, one schema version sequence and one policy for locks, foreign keys and recovery. Distinct read-only and writable configurations may serve the same file. |
| Table family | `app/<feature>/db/` | Declare tables, indexes, constraints and queries. Register tables explicitly before migration. Map rows to typed values at this boundary. |
| User operation | Owning service | Open a short transaction and lend its session to all participating repositories. Commit once on success. Roll back the entire operation on failure. |
| External computation | Worker outside the transaction | Read a pinned input, release the connection, compute, then recheck authority and versions inside the result transaction. |

The database owner creates one session factory. Each operation gets a fresh session for its Core statements. The owner checks the application ID, format, tables and indexes before lending the session. This check uses the exact SQLite declarations emitted by the pinned SQLAlchemy dialect. Run the historical file tests before changing it. The SQLite writer reserves its lock with `BEGIN IMMEDIATE` before checking identifiers. A conflicting lock has a five-second wait limit. A route must never decide when a repository commits. A nested call borrows the current transaction. An engine is long-lived. A connection carrying a transaction belongs to one operation. See [SQLAlchemy connections](https://docs.sqlalchemy.org/en/20/core/connections.html).

A project history uses the `(project_id, ordinal)` indexes to read each collection in insertion order. Each record stores its passages as one ordered JSON array, preserving repeated passages and exact text. The composite keys `(project_id, id)` support lookup and enforce both claim references. While holding the writer reservation, the repository also checks the other record type and the project header for an ID collision. Before reconstructing a history or upgrading version 1, SQLite checks the file's foreign keys in the same transaction. This scan catches orphaned version 2 links and keys whose raw text differs even when both decode to the same UUID. A broken reference anywhere in the file blocks history reads. Only records for the selected project are decoded and returned.

## Trace the data before writing SQL

1. List the identities, owners, expected cardinalities and common queries. A pipeline can exist before project selection. An observation can predate a project. A shared source version may serve several claims.
2. Make scope enforceable. For example, link an objection's `(project_id, claim_id)` to a unique pair on the claim. Apply the same scope to a counterclaim. Validate pipeline and workspace membership before returning data. Never join by title, display order or filename.
3. Give revisions stable identities and explicit predecessors. Reference the cited revision. Store ordered passages with an ordinal so repeated passages survive a round trip. Model relationships and frequently filtered fields as columns. Use versioned JSON for genuinely variable payloads.
4. Design indexes around the actual predicate and order, including tie breaks. For recent decisions in one pipeline, inspect the plan for a pipeline filter followed by decision time and ID. Measure write cost. Search indexes and charts must be rebuildable from committed records.
5. State the conflict policy before writing. A stale version must leave the original intact. Bound lock waits and expose a retryable error. After an uncertain response, look up the submitted operation identity and compare the saved content before any retry.

## Work through a failure

Suppose a completed run adds a result, links two sources and appends a review event. Put all database changes in the same transaction. If the second link points outside the allowed scope, a fresh connection must find none of those changes. Record any separate failure report under the failed attempt. A previous complete run stays readable. Publish a status update only after commit.

For large files, stage permitted bytes and verify their digest before committing a reference. Account for interruption between storage and commit. Clean up only unreferenced staging objects. Verify persisted bytes before use. SQLite rollback alone cannot undo filesystem writes.

## Change a format safely

- Keep the existing file reader and its [explicit recovery](../project-operations.md#recovery) contract. A read cannot create, upgrade or silently repair a project. Check the full version 1 history before its first append. The new link table, version 2 header and append must commit together. An unreadable prior citation or a failed link must leave version 1 intact.
- Format 3 uses one current mapping registry for the workspace. Only the historical standalone declarations have separate, frozen metadata. They must never enter the workspace creation path. Versions 1 and 2 remain single-project files. The CLI refuses to add a second project to either. There is no automatic conversion to format 3. A future import must use a fresh destination, preserve identity, order and links, and verify them by reopening before switching.
- Back up a closed workspace or use a [consistent SQLite backup](https://www.sqlite.org/backup.html). Include a manifest for external artifacts, drafts and schema versions. Restore into a fresh location and verify it before activation. A database-only copy cannot establish that all attachments survived. Freshness requires a separately retained reference.
- Exercise identical names, conflicting writers, interrupted upgrades, an unknown future format, a missing attachment and rollback after a partial write. Check both the old and new readers where compatibility is promised. Follow [verification](verification.md).
